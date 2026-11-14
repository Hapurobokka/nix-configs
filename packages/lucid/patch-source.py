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
}
if changed_configs != expected_configs:
    raise RuntimeError(f"unexpected writable QML paths: {changed_configs ^ expected_configs}")
# Other upstream state files use URLs relative to the application source.
# Move writers and readers together; bundled emoji/icon data stays immutable.
for name, old, relative in [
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
    'description: "~/.config/quickshell/lucidprefs/prefs.json"',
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
    ("Idle.qml", ["apply()"], "LUCID_MANAGE_IDLE"),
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
replace("support/wallpaper/set-wallpaper.sh", '''if [[ "$MODE" == auto ]]; then
    MODE=$("$LUCID_DIR/wallpaper-mode.sh" "$WALLPAPER" 2>/dev/null) || MODE=""
    [[ "$MODE" == light || "$MODE" == dark ]] || MODE="$(cat "$CURRENT_MODE_FILE" 2>/dev/null || echo dark)"
    [[ "$MODE" == light ]] || MODE=dark
fi''', '# Nix wallpaper-only mode deliberately leaves the color mode unchanged.')
replace("support/wallpaper/set-wallpaper.sh", '''printf '%s' "$MODE" > "$CURRENT_MODE_FILE"''',
        '# Do not change current_mode: appearance is owned separately.')
replace("support/wallpaper/set-wallpaper.sh",
        '# the picture is up; everything below only re-derives colours, and that is what',
        '# Nix boundary: optional shell palette only, never upstream app writers.\n'
        'if [[ "${LUCID_ENABLE_WALLPAPER_COLORS:-0}" == 1 ]]; then\n'
        '    "$LUCID_LIB_DIR/support/lucid/wallpaper-palette.py" "$WALLPAPER" \\\n'
        '        || echo "warning: wallpaper applied, but Lucid colors could not be generated" >&2\n'
        'fi\nexit 0\n\n'
        '# the picture is up; everything below only re-derives colours, and that is what')
replace("lucidlumen/lumen", "--portal) portal_on; exit 0 ;;",
        '--portal) echo "Portal routing is managed by NixOS, not this launcher." >&2; exit 1 ;;')
replace("lucidlumen/lumen", "--portal-off) portal_off; exit 0 ;;",
        '--portal-off) echo "Portal routing is managed by NixOS, not this launcher." >&2; exit 1 ;;')
replace(
    "support/lucid/launch-shell.sh", "if [[ -x $sync_sddm ]]; then",
    'if [[ ${LUCID_MANAGE_APPEARANCE:-0} == 1 && -x $sync_sddm ]]; then',
)
print("Applied Lucid Nix compatibility changes (preferences, helpers, integration guards).")
