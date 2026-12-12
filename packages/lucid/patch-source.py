"""Compatibility changes for the pinned Lucid source; never run its installer.

All targeted replacements fail closed when upstream changes. This is an initial
application port, not permission for Lucid to manage the rest of the desktop.
"""

from pathlib import Path
import json
import re
import sys

root = Path(sys.argv[1]).resolve()


def replace(name, old, new, count=1):
    path = root / name
    text = path.read_text()
    actual = text.count(old)
    if actual != count:
        raise RuntimeError(f"{name}: expected {count} matches, found {actual}: {old!r}")
    path.write_text(text.replace(old, new))


def guard(name, signature, variable):
    replace(
        name,
        signature,
        signature
        + f'\n        // Nix owns this integration until explicitly enabled.\n'
        + f'        if (Quickshell.env("{variable}") !== "1")\n'
        + '            return;\n',
    )


# Keep the upstream desktop-entry parser and its visibility/action handling.
# Only replace enumeration: XDG roots can contain spaces and Nix symlinks.
desktop_lister = root / "support/lucid/list-desktop-files.py"
if desktop_lister.exists():
    raise RuntimeError("upstream now provides list-desktop-files.py; review the port")
desktop_lister.write_bytes(Path(__file__).with_name("list-desktop-files.py").read_bytes())
desktop_lister.chmod(0o755)
palette_helper = root / "support/lucid/wallpaper-palette.py"
if palette_helper.exists():
    raise RuntimeError("upstream now provides wallpaper-palette.py; review the port")
palette_helper.write_bytes(Path(__file__).with_name("wallpaper-palette.py").read_bytes())
palette_helper.chmod(0o755)
legacy_app_scan = (
    'for d in "$HOME/.local/share/applications" '
    '"$HOME/.local/share/flatpak/exports/share/applications" '
    '/var/lib/flatpak/exports/share/applications /usr/local/share/applications '
    '/usr/share/applications /var/lib/snapd/desktop/applications; '
    'do [ -d "$d" ] && find "$d" -maxdepth 1 -name \'*.desktop\' -print0; done | '
    'awk -v RS=\'\\0\' -F/ \'!seen[$NF]++ { printf "%s%c", $0, 0 }\' | '
)
replace(
    "luciddocks/Dock.qml",
    json.dumps(legacy_app_scan)[1:-1],
    json.dumps('\"$LUCID_LIB_DIR/support/lucid/list-desktop-files.py\" | ')[1:-1],
)

# The fallback image is application data, not a writable configuration file.
replace(
    "Lockscreen.qml",
    '(Quickshell.env("HOME") + "/.config/quickshell/assets/fallback.jpg")',
    'Qt.resolvedUrl("assets/fallback.jpg").toString().replace("file://", "")',
)

# Quickshell's qs import root stays in the store. Only the JSON files that were
# historically mixed into that root move into the per-user config directory.
home = r'(?:Quickshell\.env\([\"\']HOME[\"\']\)|(?:\w+\.)+home)'
config = re.compile(home + r'\s*\+\s*"/\.config/quickshell/([^\"]+)"')
helper = re.compile(home + r'\s*\+\s*"/\.config/lucid/([\w-]+\.(?:py|sh))"')
wallpaper = re.compile(
    home + r'\s*\+\s*"/\.config/hypr/scripts/wallpaper/set-wallpaper\.sh"'
)
changed_configs = set()
for path in sorted(root.rglob("*.qml")):
    text = path.read_text()
    text, count = config.subn(r'Quickshell.env("LUCID_CONFIG_HOME") + "/\1"', text)
    if count:
        changed_configs.add(str(path.relative_to(root)))
    text = helper.sub(
        r'Quickshell.env("LUCID_LIB_DIR") + "/support/lucid/\1"', text
    )
    text = wallpaper.sub(
        'Quickshell.env("LUCID_LIB_DIR") + "/support/wallpaper/set-wallpaper.sh"', text
    )
    path.write_text(text)
expected_configs = {
    "Theme.qml", "lucidbar/Theme.qml", "Prefs.qml", "Alarms.qml", "Agenda.qml",
    "Chrono.qml", "Widgets.qml", "DesktopIcons.qml", "lucidlumen/Lumen.qml",
    "lucidprint/PrintApp.qml",
}
if changed_configs != expected_configs:
    raise RuntimeError(f"unexpected writable QML paths: {changed_configs ^ expected_configs}")
# Other upstream state files use URLs relative to the application source.
# Move writers and readers together; bundled emoji/icon data stays immutable.
for name, old, relative in [
    ("Lockscreen.qml", 'lucidkeys/state.json', 'lucidkeys/state.json'),
    ("lucidwidgets/ShortcutsWidget.qml", '../luciddocks/pinned.json', 'luciddocks/pinned.json'),
    ("lucidbar/Mpris.qml", './mpris_shazam.json', 'lucidbar/mpris_shazam.json'),
    ("lucidmoji/Moji.qml", './state.json', 'lucidmoji/state.json'),
    ("lucidmoji/Moji.qml", './config.json', 'lucidmoji/config.json'),
    ("luciddocks/Dock.qml", './usage.json', 'luciddocks/usage.json'),
    ("luciddocks/Dock.qml", './wallpaper.json', 'luciddocks/wallpaper.json'),
    ("luciddocks/Dock.qml", './pinned.json', 'luciddocks/pinned.json'),
    ("lucidkeys/Keyboard.qml", './state.json', 'lucidkeys/state.json'),
]:
    replace(name, f'Qt.resolvedUrl("{old}")',
            f'Quickshell.env("LUCID_CONFIG_HOME") + "/{relative}"')

replace(
    "lucidprefs/AboutPage.qml",
    'description: I18n.tr("~/.config/quickshell/lucidprefs/prefs.json")',
    'description: Quickshell.env("LUCID_CONFIG_HOME") + "/lucidprefs/prefs.json"',
)
replace(
    "lucidprefs/AboutPage.qml",
    '["sh", "-c", "xdg-open ~/.config/quickshell/lucidprefs"]',
    '["xdg-open", Quickshell.env("LUCID_CONFIG_HOME") + "/lucidprefs"]',
)
replace(
    "support/lucid/lucid_palette.py",
    'os.path.expanduser("~/.config/quickshell/lucidprefs/prefs.json")',
    'os.path.join(os.environ["LUCID_CONFIG_HOME"], "lucidprefs/prefs.json")',
)
for name in ["support/lucid/matugen-options.sh", "support/wallpaper/set-wallpaper.sh"]:
    replace(name, "$HOME/.config/quickshell/lucidprefs/prefs.json",
            "$LUCID_CONFIG_HOME/lucidprefs/prefs.json")

# Explicit IPC automation/debugging uses the same apply path as the picker;
# this avoids a second setter with different state/transition behavior.
replace("luciddocks/Dock.qml", '        function wallpaper(): void {', '''        function setWallpaper(path: string): void {
            dockWindow.applyWallpaper(path);
        }

        function wallpaper(): void {''')

# Ship built-in catalogues with the application; imported ones are preferences.
replace("I18n.qml", 'Quickshell.env("HOME") + "/.config/lucid/i18n"',
        'Quickshell.env("LUCID_CONFIG_HOME") + "/i18n"')

# This port does not manage the display manager. Do not start the new automatic
# SDDM sync or let the preview/editor publish layout or weather data to it.
replace("LockStyle.qml", '''        if (!Prefs.loaded || !Prefs.lockLoginSync)
            return ;''', '''        // The login screen is managed outside Lucid on NixOS.
        return;''')
replace("lucidprefs/LockscreenPage.qml", '        title: I18n.tr("LOGIN SCREEN")',
        '        title: I18n.tr("LOGIN SCREEN")\n        visible: false')

# Cava's immutable default config is shipped with the application.
replace(
    "lucidbar/Mpris.qml",
    'Quickshell.env(\'HOME\') + "/.config/cava/quickshell.conf"',
    'Quickshell.env("LUCID_LIB_DIR") + "/support/cava/quickshell.conf"',
)

# With the pinned Quickshell/Qt combination, -d loses the IPC socket even for a
# minimal config. Detach before exec instead, preserving the no-duplicate flag
# and upstream's lock/IPC reuse protocol without Qt's daemonization path.
for name, count in [("lucidlumen/lumen", 2), ("lucidlens/lens", 1), ("lucidclock/clock", 1)]:
    replace(name, 'qs -p "$entry" -n -d 9>&- &>/dev/null',
            'setsid qs -p "$entry" -n 9>&- &>/dev/null &', count=count)

# Do not let a background timer or an update button invoke the Arch installer.
for signature in ["function check() {", "function checkBeta() {", "function launch(source) {"]:
    replace("Updates.qml", signature, signature + '\n        // Updated through Nix, never through the Arch installer.\n        return;\n')
replace("Prefs.qml", "property bool updateCheck: true", "property bool updateCheck: false")

# Password-only locker. External unlock requests and animation callbacks are
# not authentication; only a successful PAM conversation can release the lock.
# Quickshell 0.3.2 can unlock while transferring a lock to a fresh QML graph.
# Nix-store code is immutable: disable source watching, not JSON/FileView
# preference/palette watchers. The port tests reject explicit QML reloads.
replace("shell.qml", '''    Component.onCompleted: {
        void KdeConnect.installed;''', '''    Component.onCompleted: {
        Quickshell.watchFiles = false;
        void KdeConnect.installed;''')
replace("Lockscreen.qml", 'property bool locked: false', '''property bool locked: false
    property bool secure: false
    property bool pamAvailable: false
    FileView {
        path: "/etc/pam.d/lucid-lock"
        preload: true
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: root.pamAvailable = true
        onLoadFailed: root.pamAvailable = false
    }''')
replace("Lockscreen.qml", '// /etc/pam.d/login is the one service every distro ships for a local seat', '// Dedicated NixOS password-authentication policy, not the login stack.')
replace("Lockscreen.qml", 'property string pamConfig: "login"', 'readonly property string pamConfig: "lucid-lock"')
for signature in ["function lock(settle) {", "function lockNow() {"]:
    replace("Lockscreen.qml", signature, signature + '''
        if (!root.pamAvailable) {
            console.error("Lucid locking needs /etc/pam.d/lucid-lock; apply NixOS first.");
            return;
        }
''')
replace("Lockscreen.qml", "function startFinger() {", "function startFinger() {\n        return; // Nix port: password-only authentication.\n")
replace("Lockscreen.qml", '''if (result === PamResult.Success) {
                root.grant();
                return ;
            }
            root.retryFinger();''', 'root.stopFinger(); // A fingerprint result cannot grant this lock.')
replace("Lockscreen.qml", "function error(text) {", "function error(text) {\n        root.pending = \"\";\n")
replace("Lockscreen.qml", "function release() {",  "function release() {\n        if (!root.granted || !root.locked) return;\n")
start = (root / "Lockscreen.qml").read_text()
match = re.search(r"    function requestUnlock\(\) \{.*?\n    \}\n", start, re.S)
if not match:
    raise RuntimeError("Lockscreen requestUnlock layout changed")
replace("Lockscreen.qml", match.group(0), '''    function requestUnlock() {
        console.warn("External unlock ignored: password authentication is required.");
    }
''')
# Do not turn a solid lock surface transparent or mutate compositor settings
# during unlock. The authenticated exit animation works against a black surface.
replace("Lockscreen.qml", "onLeavingChanged: {", "onLeavingChanged: {\n        return; // Keep session_lock_xray disabled.\n")
replace("Lockscreen.qml", "function restoreXray() {", "function restoreXray() {\n        return; // No compositor-wide xray changes in this port.\n")
replace("Lockscreen.qml", 'root.locked ? "true" : "false"', 'root.secure ? "true" : "false"')
replace("Lockscreen.qml", "onLockedChanged: root.pushLockedHint()", "onSecureChanged: root.pushLockedHint()")
replace("Lockscreen.qml", "        root.pushLockedHint();\n        root.restoreXray();", "        root.restoreXray();")
replace("Lockscreen.qml", '"locked": root.locked,', '''"locked": root.locked,
                "secure": root.secure,
                "enabled": Quickshell.env("LUCID_ENABLE_LOCKING") === "1",
                "pamAvailable": root.pamAvailable,''')
replace("lucidlock/Lock.qml", "        locked: Lockscreen.locked", '''        locked: Lockscreen.locked
        onSecureChanged: Lockscreen.secure = secure
        Component.onCompleted: Lockscreen.secure = secure''')
replace("lucidlock/Lock.qml", 'color: Lockscreen.seeThrough ? "transparent" : "black"', 'color: "black"')
replace("lucidlock/Lock.qml", '''primary: !Monitors.mainScreen || pane.screen === Monitors.mainScreen
                capture:''', '''primary: true // Authenticate on any output, even with the preferred monitor disconnected.
                capture:''')

# The always-on display changes backlight settings independently of Idle.qml,
# including on startup if it finds saved state. Honor the same opt-in and do
# not put that state at a predictable path in a shared /tmp directory.
replace("Aod.qml", "readonly property bool enabled: Prefs.loaded && Prefs.aodEnabled", '''readonly property bool manageBacklight: Quickshell.env("LUCID_MANAGE_IDLE") === "1" && !!Quickshell.env("XDG_RUNTIME_DIR")
    readonly property bool enabled: root.manageBacklight && Prefs.loaded && Prefs.aodEnabled''')
replace("Aod.qml", '(Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/lucid-aod-backlight"',
        'Quickshell.env("XDG_RUNTIME_DIR") + "/lucid-aod-backlight"')
replace("Aod.qml", "function runRestore() {\n        if (root.dozing)",
        "function runRestore() {\n        if (!root.manageBacklight || root.dozing)")
replace("Prefs.qml", '"aodEnabled": true,', '"aodEnabled": false,')
replace("Prefs.qml", 'property bool aodEnabled: true', 'property bool aodEnabled: false')

# These defaults protect Nix/Home Manager-owned settings. They are integration
# boundaries, NOT a sandbox: GUI actions and system services still need review.
for name, functions, variable in [
    ("Env.qml", ["apply()", "buildShadowless()"], "LUCID_MANAGE_APPEARANCE"),
    ("Glass.qml", ["apply()"], "LUCID_MANAGE_APPEARANCE"),
    ("Glass.qml", ["writeRules()", "syncBorders()"], "LUCID_MANAGE_HYPRLAND"),
    ("HyprConfig.qml", ["write()", "applySaved(reload, restoring, nudge)"], "LUCID_MANAGE_HYPRLAND"),
    ("Monitors.qml", ["writeRules()"], "LUCID_MANAGE_HYPRLAND"),
    ("Specials.qml", ["write()"], "LUCID_MANAGE_HYPRLAND"),
    ("Startup.qml", ["write()"], "LUCID_MANAGE_HYPRLAND"),
    ("Keybinds.qml", ["save(list)"], "LUCID_MANAGE_HYPRLAND"),
    ("LiveWall.qml", ["sync()", "makeLockCopy()"], "LUCID_ENABLE_LIVE_WALLPAPER"),
    ("Idle.qml", ["apply()", "syncAutostart()", "runAutostart()"], "LUCID_MANAGE_IDLE"),
    ("NightLight.qml", ["flush()"], "LUCID_MANAGE_NIGHT_LIGHT"),
    ("Lockscreen.qml", ["lock(settle)", "lockNow()"], "LUCID_ENABLE_LOCKING"),
    ("luciddocks/Dock.qml", ["switchTheme(id)"], "LUCID_MANAGE_APPEARANCE"),
    ("luciddocks/Dock.qml", ["applyWallpaper(path, origin)"], "LUCID_MANAGE_WALLPAPER"),
    ("Templates.qml", ["renderAll()", "renderOnly(name)"], "LUCID_MANAGE_APPEARANCE"),
]:
    for function in functions:
        guard(name, f"function {function} {{", variable)
replace(
    "HyprConfig.qml", "function buildCursorPlugin() {",
    "function buildCursorPlugin() {\n        // A plugin must be built against NixOS's exact Hyprland package.\n        return;\n",
)

# PolkitAgent registers on construction; it has no enabled property in 0.3.2.
replace("Polkit.qml", "readonly property bool registered: agent.isRegistered",
        "readonly property bool registered: agentLoader.item ? agentLoader.item.isRegistered : false")
replace(
    "Polkit.qml",
    "    PolkitAgent {\n        id: agent\n\n        onAuthenticationRequestStarted: root.begin(agent.flow)\n    }",
    '''    Loader {
        id: agentLoader
        active: Quickshell.env("LUCID_MANAGE_POLKIT") === "1"
        sourceComponent: Component {
            PolkitAgent {
                onAuthenticationRequestStarted: root.begin(flow)
            }
        }
    }''',
)
replace("Polkit.qml", "if (agent.flow === null && root.open && !root.preview && !root.granted)",
        "if ((!agentLoader.item || agentLoader.item.flow === null) && root.open && !root.preview && !root.granted)")
replace("Polkit.qml", "target: agent\n", "target: agentLoader.item\n")

# Do not register a competing Bluetooth pairing/OBEX agent by default.
for name in ["BtAgent.qml", "BtReceive.qml"]:
    replace(name, "readonly property bool active:",
            'readonly property bool active: Quickshell.env("LUCID_MANAGE_BLUETOOTH") === "1" &&')

# Script-side entry points can also rewrite app configs or install portal files.
for name in ["apply-theme.sh", "apply-colour.sh", "set-mode.sh", "render-templates.sh",
             "sync-starship.sh", "sync-sddm.sh", "setup-zen.sh"]:
    path = root / "support/lucid" / name
    text = path.read_text()
    first, rest = text.split("\n", 1)
    path.write_text(first + '\nif [ "${LUCID_MANAGE_APPEARANCE:-0}" != 1 ]; then\n'
                    '    echo "Lucid appearance management is disabled in this initial Nix port." >&2\n'
                    '    exit 1\nfi\n' + rest)
path = root / "support/wallpaper/set-wallpaper.sh"
first, rest = path.read_text().split("\n", 1)
path.write_text(first + '\nif [ "${LUCID_MANAGE_WALLPAPER:-0}" != 1 ]; then\n'
                '    echo "Lucid wallpaper management is disabled in this initial Nix port." >&2\n'
                '    exit 1\nfi\n' + rest)
# Keep upstream image transitions/output rules, but route optional shell colors
# through the isolated Matugen helper; never recolor apps or launch untested video
# player. The mode argument remains accepted for callers, without changing it.
replace("support/wallpaper/set-wallpaper.sh", 'LUCID_DIR="$HOME/.config/lucid"',
        'LUCID_DIR="${LUCID_CONFIG_HOME:-${XDG_CONFIG_HOME:-$HOME/.config}/lucid}"')
replace("support/wallpaper/set-wallpaper.sh", 'WALLPAPER="${1:-}"', '''WALLPAPER="${1:-}"
if [[ "$WALLPAPER" == --restore ]]; then
    [[ -r "$HOME/.cache/current_wallpaper" ]] || exit 0
    WALLPAPER=$(cat "$HOME/.cache/current_wallpaper")
    if [[ -z "$WALLPAPER" || ! -f "$WALLPAPER" ]]; then
        echo "Lucid: saved wallpaper is unavailable; leaving the background unchanged." >&2
        exit 0
    fi
fi''')
replace("support/wallpaper/set-wallpaper.sh",
        '    LIVE="$WALLPAPER"',
        '    echo "Lucid: video wallpapers are not supported by the static-wallpaper port." >&2\n    exit 1\n    LIVE="$WALLPAPER"')
replace("support/wallpaper/set-wallpaper.sh", '''if ! "$WP_CLI" query &>/dev/null; then
    "$WP_DAEMON" &>/dev/null &
    sleep 0.5
fi''', '''if ! "$WP_CLI" query &>/dev/null; then
    "$WP_DAEMON" &>/dev/null &
    ready=0
    for ((attempt=0; attempt<100; attempt++)); do
        if "$WP_CLI" query &>/dev/null; then ready=1; break; fi
        sleep 0.05
    done
    if [[ "$ready" != 1 ]]; then
        echo "Lucid: wallpaper daemon did not become ready." >&2
        exit 1
    fi
fi''')
replace("support/wallpaper/set-wallpaper.sh",
        '|| { [[ -n "$out" ]] && echo "warning: could not set the wallpaper on $out" >&2; }',
        '|| { echo "error: could not set the wallpaper on ${out:-all outputs}" >&2; return 1; }')
# Upstream now prewarms palettes and can install one *before* changing the
# wallpaper. Neither path may bypass the port's opt-in shell-only generator.
replace("luciddocks/wallpaper-thumbs.sh", '''WALL_SCRIPT="$HOME/.config/hypr/scripts/wallpaper/set-wallpaper.sh"
if [[ -x "$WALL_SCRIPT" ]]; then
    ( "$WALL_SCRIPT" --warm ${LIVE:+--live} "$DIR" ) </dev/null &>/dev/null &
fi''', '# Nix port does not prewarm upstream palettes.')
replace("support/wallpaper/set-wallpaper.sh", '''    shift
    warm_palettes "$@"
    exit 0''', '    exit 0 # Nix port does not prewarm upstream palettes.')
replace("support/wallpaper/set-wallpaper.sh", '''else
    # decided here rather than by the shell afterwards: a second run to switch
    # the mode would put the picture up again, dropping a video for its frame
    # and pulling the picker back to a picture it has moved past. and before
    # the picture goes up, so that its kept palette can go up with it
    if [[ "$MODE" == auto ]]; then
        MODE=$("$LUCID_DIR/wallpaper-mode.sh" "$WALLPAPER" 2>/dev/null) || MODE=""
        [[ "$MODE" == light || "$MODE" == dark ]] || MODE="$(cat "$CURRENT_MODE_FILE" 2>/dev/null || echo dark)"
        [[ "$MODE" == light ]] || MODE=dark
    fi

    # the request, for the colour stage below. the mtime is in there so that
    # overwriting a wallpaper in place still counts as a change; nothing else
    # about the request can move the palette. the file's own mtime is when the
    # newest request came in, which is what settle waits on. written before the
    # picture goes up: from here on no older run still at work can put its
    # palette up over this one's
    REQUEST=$(request_for "$CURRENT_THEME" "$MODE" "$WALLPAPER")
    printf '%s\\n' "$REQUEST" > "$COLOUR_WANT"
    put_kept
fi''', 'fi')
replace("support/wallpaper/set-wallpaper.sh", '''printf '%s' "$MODE" > "$CURRENT_MODE_FILE"''',
        '# Do not change current_mode: appearance is owned separately.')
# Keep the background image-fit cache, but pass paths to the child as data.
replace("support/wallpaper/set-wallpaper.sh",
        r'''bash -c "$(declare -f fit_key make_fit_copies); FIT_DIR='$FIT_DIR' FIT_SIZE='$FIT_SIZE' make_fit_copies \"\$@\"" _ "${FIT_TODO[@]}"''',
        r'''FIT_DIR="$FIT_DIR" FIT_SIZE="$FIT_SIZE" bash -c "$(declare -f fit_key make_fit_copies); make_fit_copies \"\$@\"" _ "${FIT_TODO[@]}"''')
marker = '# the picture is up, and so is its palette if it had one kept; everything below'
text = path.read_text()
if text.count(marker) != 1:
    raise RuntimeError("set-wallpaper.sh: post-apply colour pipeline changed")
path.write_text(text.split(marker, 1)[0] + '''# Nix boundary: optional shell palette only, never upstream app writers.
if [[ "${LUCID_ENABLE_WALLPAPER_COLORS:-0}" == 1 ]]; then
    "$LUCID_LIB_DIR/support/lucid/wallpaper-palette.py" "$WALLPAPER" \\
        || echo "warning: wallpaper applied, but Lucid colors could not be generated" >&2
fi
''')
replace("lucidlumen/lumen", "--portal) portal_on; exit 0 ;;",
        '--portal) echo "Portal routing is managed by NixOS, not this launcher." >&2; exit 1 ;;')
replace("lucidlumen/lumen", "--portal-off) portal_off; exit 0 ;;",
        '--portal-off) echo "Portal routing is managed by NixOS, not this launcher." >&2; exit 1 ;;')
replace(
    "support/lucid/launch-shell.sh", "if [[ -x $sync_sddm ]]; then",
    'if [[ ${LUCID_MANAGE_APPEARANCE:-0} == 1 && -x $sync_sddm ]]; then',
)
print("Applied Lucid Nix compatibility changes (preferences, helpers, integration guards).")
