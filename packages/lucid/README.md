# Lucid: initial Nix package

This packages [Lucid](https://github.com/Sn3akyy1/lucid), a Quickshell desktop
shell for Hyprland, without running its Arch installer. The package alone does
not enable a desktop shell. This repository's Home Manager configuration now
selects Lucid for a short, unlocked **Hyprland trial**, while keeping Noctalia
on niri. The prepared changes require explicit user activation and a fresh login.
The package passes build checks and isolated headless runtime smoke tests.
Live system-service integration is not yet comprehensively validated.

## Source and dependencies

- Upstream version: `1.21`, revision
  `d1bcf8a69ddf76e8ed4be6bd4fc351b67ace3e00`.
- `fetchgit` uses a partial, sparse checkout excluding `/wallpapers/`. That avoids
  downloading the roughly 1.2 GiB optional wallpaper collection; the shell's
  fallback image and bundled fonts remain included.
- The source has a fixed recursive hash; no new flake input or lock update is
  required. Update the revision/hash and review `patch-source.py` together.
- Quickshell, Qt modules (including QtQuick.Pdf through `qtwebengine`), Python
  libraries and common runtime tools come from the existing nixpkgs pin.
- Host services remain host services: this package does not enable networking,
  Bluetooth/OBEX, UPower, UDisks, GVfs, accountsservice, portals or PAM policies.
  Optional integrations such as KDE Connect are not installed automatically.

## Entry points

Build and check it without changing desktop configuration or a `result` link:

```sh
out=$(nix build --no-link --print-out-paths --no-write-lock-file .#lucid)
"$out/bin/lucid" --version
"$out/bin/lucid" --help
"$out/bin/lucid" --explain
"$out/bin/lucid" --check-runtime
```

Building does not activate anything. These four diagnostic options do not start
the shell. `--explain` probes graphics-driver information; `--check-runtime`
checks libraries, executable availability, QML imports and QML syntax only.

The package provides `lucid`, `lucid-lumen`, `lucid-lens` and `lucid-clock`.
`lucid ipc ...` explicitly addresses this package's `shell.qml`, rather than
relying on Quickshell's default configuration discovery. Other shell arguments
are passed to Quickshell, with the package's configuration path supplied.

The launcher discovers applications in `$XDG_DATA_HOME/applications` (default
`~/.local/share/applications`) and the `applications` directories in
`$XDG_DATA_DIRS`, including symlinked Nix profiles. The first desktop filename
wins, including user `Hidden`/`NoDisplay` overrides. Upstream's top-level scan,
visibility filters, desktop actions and Flatpak/Snap fallbacks are retained;
no mutable copies of Nix desktop entries are needed.

**Do not launch the shell alongside Noctalia.** Both want notification and other
session resources. For the prepared trial, apply the Home Manager configuration
and use a fresh Hyprland login rather than starting both shells in one session.

## Opt-in Home Manager integration

The module at `home-manager/desktop/lucid.nix` is discovered automatically by this
repository's existing import-tree scope. Both enable flags default to `false` in
the reusable module. This host's `home-manager/desktop/hyprland.nix` explicitly
enables both for the trial; this has not been activated by the coding agent.

For install-only use, enable the package and leave `systemd.enable` disabled:

```nix
programs.lucid.enable = true;
```

The module provides:

| Option | Default | Effect when Lucid is enabled |
|---|---|---|
| `programs.lucid.package` | Local package built with Home Manager's `pkgs` | Package used by every launcher and unit |
| `programs.lucid.desktopEntries.enable` | `true` | Declarative `lucid.lumen`, `lucid.lens` and `lucid.clock` entries |
| `programs.lucid.systemd.enable` | `false` | Start the shell with `hyprland-session.target` |
| `programs.lucid.wallpaper.enable` | `false` | Still-image selection and login restoration, without app recoloring |
| `programs.lucid.wallpaper.colors.enable` | `false` | Matugen wallpaper colors for Lucid only; requires wallpaper support |

Desktop entries use the Nix wrappers and store-installed icons. They include
Lumen's New Window action and Clock's alarms/timer/stopwatch/reminder actions.
They do not declare MIME handlers or change defaults, install D-Bus activation
services, or replace file-dialog portals. Existing NixOS portal routing stays
in charge. The module does not write mutable preferences as Home Manager files.

For other flakes, import this flake's `homeModules.lucid` output (using your own
input name), then enable the same options:

```nix
imports = [ inputs.nix-configs.homeModules.lucid ];
programs.lucid.enable = true;
```

### Optional Hyprland autostart

The prepared trial enables the service and removes Noctalia's startup from
`hyprland.lua`. Noctalia's package/module and niri configuration are unchanged.
When adapting this module elsewhere, remove the previous shell's **Hyprland**
autostart first; do not globally remove Noctalia if niri still needs it.

```nix
programs.lucid = {
  enable = true;
  systemd.enable = true;
};
```

The service requires Home Manager's Hyprland module and its systemd integration.
It starts/stops with `hyprland-session.target`, not niri or the general graphical
target. It runs in the foreground with no-duplicate protection and refuses to
start without the imported Hyprland/Wayland environment and a live instance
socket, or while another daemon owns `org.freedesktop.Notifications`. This guard
does not stop other shells or eliminate a race with a competing autostart: remove
the old Hyprland startup explicitly first. No service is started by evaluation
or building this module's check.

The unit explicitly sets the wallpaper and shell-color gates from their options
and keeps every unvalidated appearance/compositor/locking/video gate at `0`,
overriding inherited opt-ins. This host opts into wallpapers and Lucid-only colors. The existing polkit agent,
portals, idle/locking setup and other declarative settings are not replaced.
These safeguards do not validate live service integration or make unsupported
appearance/video features work.

### Wallpapers and Lucid-only colors

`home-manager/desktop/hyprland.nix` enables `programs.lucid.wallpaper.enable = true`
and `programs.lucid.wallpaper.colors.enable = true` for this trial. Reapply Home Manager yourself to use it; the agent does not restart
the running shell or change your current wallpaper. Since this host enables
Home Manager's service switching, applying the update may restart Lucid.

The package includes `awww` and `awww-daemon` from the existing nixpkgs pin. The
picker retains upstream still-image transitions and per-monitor output rules.
A selected image is saved in `~/.cache/current_wallpaper` and restored before the
shell starts on the next login/service restart. Missing/deleted saved images are
skipped without preventing shell startup. The daemon is started on demand;
when spawned by Lucid it lives in the shell service's cgroup and ends when that
service/session ends. An already-running backend is reused rather than stopped.

Wallpaper support alone does not generate colors. The separate `wallpaper.colors`
opt-in uses pinned Matugen 4.2.0 in `--dry-run` mode with an explicit empty config:
user templates, hooks, application reloads and wallpaper commands cannot run.
Only the immutable bundled Quickshell color template is mapped from Matugen's
JSON into `~/.cache/quickshell/matugen.json`, then `~/.cache/current_theme` is set
to `matugen`. Lucid watches this palette and recolors itself and its bundled apps.
GTK, Kitty, Starship, Hyprland settings and the login screen are not recolored.
The saved dark/light mode is respected but never overwritten; invalid/absent
mode falls back to dark. Scheme/contrast/source-color JSON preferences are read
without sourcing user scripts. Failure preserves the previous palette, and
superseded requests are discarded. Disabling colors stops generation without
deleting the existing palette cache.

Video selection is rejected with a diagnostic; video playback and lock-screen
clip generation remain gated off. Neither wallpaper option enables the general
appearance or Hyprland-configuration writers.

After applying, select your image again. In the strip picker a side card is
selected first; click the centered card to apply it. You can choose your own
wallpaper folder in Settings → Theme. The optional upstream wallpaper collection
is deliberately not downloaded. For explicit automation/debugging, this IPC
method invokes the same guarded apply function as the picker:

```sh
lucid ipc call -- launcher setWallpaper '/absolute/path/to/your image.jpg'
```

The option applies to the Hyprland shell service, not global session variables
or an independent Lumen/shell invocation on another compositor. Backend failures
leave the last successfully applied wallpaper cache intact and are visible in
`journalctl --user -u lucid.service`.

## Trying the prepared Hyprland configuration

**This is an explicitly unlocked trial.** Lucid's locking remains disabled and
Super+Shift+B is intentionally unbound. Do not leave the session unattended or
rely on the Lock/Suspend UI to secure it. No idle manager or substitute locker is
enabled. Use niri with Noctalia if you need the existing locking setup.

From the repository root, record your current Home Manager generation, then
apply the configuration yourself:

```sh
home-manager generations
home-manager switch --flake '.#hapu@nixos'
```

This builds/applies the whole user configuration, including any earlier pending
changes, not just Lucid. No NixOS rebuild is needed for this trial. Save your work,
log out, and choose **Hyprland** again. The current Noctalia session is not stopped
by the configuration edits. New Lucid bindings may not work during the interval
between applying and logging back in; the terminal shortcut remains Super+E.

| Shortcut | Action |
|---|---|
| Alt+Space | Toggle Lucid launcher |
| Super+Space | Toggle control center |
| Super+Shift+Space | Toggle settings |
| Super+E | Kitty, unchanged |
| Super+Y | Yazi in Kitty, unchanged |
| Print | LucidShot region-selection overlay |
| Super+Print | LucidShot window-selection overlay |
| Volume/mic keys | `wpctl` controls; volume increase capped at 100% |
| Brightness keys | `brightnessctl`, using upstream Lucid's 5% steps |

The existing media transport bindings are unchanged. Screenshot bindings now
use LucidShot instead of Hyprshot. Saved captures use LucidShot's folder setting
(default `~/Pictures/screenshots`), not the old
`~/Imágenes/Capturas de pantalla` shortcut destination; choose a different folder
or clipboard-only behavior in Settings → Capture. LucidShot is integrated into
the shell, not a separate application/menu entry. It can also be opened with
`lucid ipc call -- snap open`.

Explore
Lumen, Lens and Clock through the application launcher or their commands.
If the bar does not appear after a fresh login, inspect rather than starting a
second shell blindly:

```sh
systemctl --user status lucid.service --no-pager
journalctl --user -u lucid.service -b --no-pager -n 80
lucid ipc show
```

If another notification daemon owns the bus name, the startup guard deliberately
skips Lucid. Static wallpapers and isolated Matugen shell colors are opted into during this trial.
Appearance, compositor-management, polkit, Bluetooth, idle/night-light, locking
and live-video gates remain off.

### Recovery

Super+E still opens a terminal independently of Lucid. Stop the trial shell with:

```sh
systemctl --user stop lucid.service
```

To restore the previous live user configuration, run the prior generation's
`/nix/store/...-home-manager-generation/activate` path shown by
`home-manager generations`, then log out and back in. For an immediate panel
while recovering, run `noctalia` only after Lucid has stopped. For a persistent
source rollback, also revert/abandon the isolated trial change before applying
this flake again; otherwise a later switch will select Lucid again. Rollback
does not delete Lucid's mutable preferences.

## Compatibility changes

- Code and assets stay under `$out/share/lucid`. The launcher creates writable
  preference directories under `${XDG_CONFIG_HOME:-$HOME/.config}/lucid`, keeping
  the upstream `lucidprefs/`, `lucidbar/`, `lucidwidgets/`, `luciddesktop/`,
  `luciddocks/`, `lucidmoji/` and `lucidkeys/` subdivisions. Relative JSON writers
  and their readers share these paths; bundled emoji/icon datasets stay in the
  store. Bundled apps read the same shell preferences.
- Runtime QML helper references point to the installed application, not scripts
  that an installer is expected to copy into `$HOME`.
- Cava uses its packaged default configuration; XKB rules and sound effects use
  store paths. The graphics launcher probes `/run/opengl-driver` on NixOS.
- Script interpreters are patched before sandboxed tests. The introspection
  setup hook supplies GdkPixbuf/Rsvg typelibs to Python helpers. The unused,
  empty upstream `lucidprefs/shell.qml` placeholder is not installed.
- Lumen/Lens/Clock detach using `setsid` before executing Quickshell, preserving
  their no-duplicate/IPC reuse behavior. Quickshell's `-d` daemonization loses its
  IPC socket with the pinned Quickshell/Qt combination; this also reproduces with
  a minimal independent QML config. The launchers avoid that path.
- Background update checks and installer-based update actions are disabled.
  The installer UI and Python updater are not installed.
- Lumen's `--portal` and `--portal-off` actions refuse to rewrite portal routing.
  The application launchers also reject `--install`, `--default` and
  `--default-videos`, which would create desktop entries bypassing Nix wrappers.
  No desktop files, default MIME associations, D-Bus services or portal files
  are installed by the standalone package; the optional Home Manager module
  owns only its three application-menu entries.

Automatic configuration writers and competing agents are off by default. The
following environment variables are **integration gates**, not a blanket
permission to run the upstream installer. Static wallpapers and isolated shell
colors have supported Home Manager opt-ins; the other gates stay developmental:

| Gate (enabled only with value `1`) | Boundary |
|---|---|
| `LUCID_MANAGE_APPEARANCE` | Environment/kitty appearance and theme/template scripts |
| `LUCID_MANAGE_HYPRLAND` | Generated monitor, workspace, startup, keybind and window settings |
| `LUCID_MANAGE_WALLPAPER` | Still-image setting/restoration; optional isolated shell colors |
| `LUCID_ENABLE_WALLPAPER_COLORS` | Matugen dry-run JSON to Lucid's palette only; no app templates/hooks |
| `LUCID_MANAGE_IDLE` | Lucid's hypridle management |
| `LUCID_MANAGE_NIGHT_LIGHT` | Scheduled night-light application |
| `LUCID_MANAGE_POLKIT` | Creation/registration of Lucid's polkit agent |
| `LUCID_MANAGE_BLUETOOTH` | Pairing and Bluetooth file-receiving agents |
| `LUCID_ENABLE_LOCKING` | Lock entry points; off until PAM and unlock are validated |
| `LUCID_ENABLE_LIVE_WALLPAPER` | Video player/lock-screen clip generation; unsupported and off |

The cursor-plugin builder is always disabled: a future package must use the
exact compositor build rather than compiling a plugin at runtime.

These guards are **not a sandbox**. Lucid still has access to the user's files,
D-Bus services and compositor IPC. Some explicitly requested GUI operations can
change live system settings. This is not yet a comprehensive XDG path conversion:
upstream cache/state paths and parts of the palette helpers still use home-based
paths. Upstream application-theme helper composition and video behavior need further work;
simply enabling their gates is not sufficient to make those features supported.

## Checks without launching Lucid

Given an unmodified checkout matching the pinned revision:

```sh
python3 packages/lucid/test-port.py /path/to/lucid-source
nix eval --offline --no-write-lock-file --raw .#lucid.drvPath
git diff --check
```

The tests apply the compatibility edits to a temporary copy, check Python and
shell syntax, and exercise the launchers with a **mock Quickshell executable**.
They verify safe help/version/backend-explanation paths, explicit IPC targeting,
XDG preference creation, refused self-registration/portal changes, and disabled
theme scripts. The same tests run during each Nix build against its already-patched
source.

After fixup, the build runs installed launchers and `--check-runtime` under an
empty environment and temporary home. It checks common helper commands, Python
and GI libraries, the GSettings appearance schema, all external QML import paths,
and QML syntax via bytecode compilation. It also verifies the checks leave the
home directory empty. The Quickshell `qs.*` imports are checked against the local
application directories; the actual engine supplies those namespaces at runtime.

These checks do not instantiate any QML components or start desktop services.
They do not establish that QML types/properties behave correctly at runtime, that
all optional features work, or that authentication/locking and live screen sharing
are safe. The isolated tests below complement these checks, but live service and
session integration still require separate approval.

## Home Manager module checks

The module's configuration matrix evaluates during `nix flake check --no-build`.
It covers disabled no-op behavior, install-only mode, menu-entry opt-out, wrapper
and package overrides, Hyprland-only service wiring, invalid session settings,
and independent wallpaper/color opt-ins with unvalidated integration gates off.
To build the small isolated check explicitly:

```sh
nix build --no-link --no-write-lock-file .#checks.x86_64-linux.lucid-home-manager
```

This validates the generated desktop entries/icons and parses the generated unit.
It tests the startup guard against synthetic Unix sockets and a private D-Bus
with no activation services, including missing/stale environments, unavailable
buses, and acquisition/release of the notification name. It also executes the
real Hyprland Lua configuration against a mock API to verify trial bindings and
startup callbacks without executing their commands. It does not run Lucid,
start/stop host services, or build/activate a full Home Manager generation.

## Isolated runtime smoke tests

These tests **run real GUI components**, but only inside a bubblewrap sandbox:

```sh
# CPU-only, headless labwc: no GPU or host compositor access.
python3 packages/lucid/test-runtime.py --prepare

# Nested Hyprland on a virtual 1280x720 output, using an explicit render node.
# Confirm the render node belongs to the intended GPU before selecting it.
python3 packages/lucid/test-runtime.py --prepare \
  --nested-hyprland --render-node /dev/dri/renderD128
```

`--prepare` builds the package and pinned test tools without installing them,
changing pins, activating anything, or creating a `result` link. Omit it when all
outputs are cached. User namespaces must be available for bubblewrap; the test
fails rather than falling back to the host session if isolation is unavailable.

The sandbox has a fresh home/runtime directory, PID/network/IPC namespaces, a
private D-Bus session with no service autoactivation, read-only store access,
and no host display/audio/system-bus sockets. The optional nested test binds
only the explicitly selected render node and read-only sysfs: no DRM card or
input devices, physical outputs, host home, or live compositor sockets.

The test opens the launcher, settings pages, emoji picker and keyboard through
private IPC. It checks seeded keyboard/emoji preferences are read and modified
on disk, opens Lumen/Lens/Clock windows, captures eight screenshots, and rejects
QML reference/type errors or failed state writes. It verifies managed desktop
settings are not written; GIO may create an empty GTK bookmarks directory.
Logs, screenshots and a temporary-home snapshot are retained under the printed
`/tmp/lucid-runtime-test.*` directory. All private processes end with the sandbox.

Add `--wallpaper` to either test command to enable the private wallpaper test.
It seeds a saved image and custom picker folder, verifies the picker opens,
invokes its exact apply function through typed IPC, checks the rendered image's
pixels, kills/restarts the private wallpaper daemon and shell, and verifies the
selected image is restored. Color mode/palette and managed settings must stay
unchanged. This mode retains three additional wallpaper screenshots.

Use `--wallpaper-colors` instead (implies `--wallpaper`) to run real Matugen:
startup, selected-image and cold-restart palettes must follow the image while
mode and managed application settings stay unchanged. `test-palette.py` also
runs during install checks with temporary homes and real Matugen, including
hostile user templates/hooks, malformed preferences and failure preservation.

For LucidShot, use `--lucidshot --nested-hyprland --render-node /dev/dri/renderD128`
(add `--prepare` if needed; it can be combined with `--wallpaper-colors`). A
pinned, test-only virtual pointer performs a real region drag and window click
inside the private compositor; it never needs `/dev/input` or `/dev/uinput`.
The test freezes the virtual output, verifies 240×120 crop pixels against that
frame, checks window bounds against an actual bundled-app window, and compares
saved PNGs with private clipboard contents. It also saves and decodes a short
silent H.264 recording with software encoding. Captures, overlay screenshots,
clipboard images and recording metadata stay in the retained test directory.
The Labwc autostart harness explicitly opens stdin on `/dev/null`, and waits for
clipboard publication after image creation. Pinned Hyprland's private window and
cursor setup uses typed Lua dispatchers, not the removed string-dispatch syntax.
Audio, hardware encoding, OCR/QR, annotation and live physical-output capture
are not established by this test. No real desktop service/clipboard is touched.

Both CPU-only labwc and nested Hyprland/OpenGL pass this smoke test. Missing
network/audio/power/Bluetooth/portal services and missing first-run preference
files produce expected warnings in the sandbox. This does **not** verify real
network/audio integration, NVIDIA offloading, authentication/unlocking, suspend,
live portals/screen sharing, or the disabled appearance/configuration writers.
