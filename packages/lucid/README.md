# Lucid: initial Nix package

This packages [Lucid](https://github.com/Sn3akyy1/lucid), a Quickshell desktop
shell for Hyprland, without running its Arch installer. It does **not** enable
Lucid, replace Noctalia, install a Home Manager module, or alter either compositor.
The package is build-validated, but its desktop behavior is not yet runtime-validated.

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

**Do not launch the shell alongside Noctalia.** Both want notification and other
session resources. Running this initial port should be a separate, supervised
test after building, not a compositor autostart change.

## Compatibility changes

- Code and assets stay under `$out/share/lucid`. The launcher creates writable
  preference directories under `${XDG_CONFIG_HOME:-$HOME/.config}/lucid`, keeping
  the upstream `lucidprefs/`, `lucidbar/`, `lucidwidgets/` and `luciddesktop/`
  subdivisions. Bundled apps read the same shell preferences.
- Runtime QML helper references point to the installed application, not scripts
  that an installer is expected to copy into `$HOME`.
- Cava uses its packaged default configuration; XKB rules and sound effects use
  store paths. The graphics launcher probes `/run/opengl-driver` on NixOS.
- Script interpreters are patched before sandboxed tests. The introspection
  setup hook supplies GdkPixbuf/Rsvg typelibs to Python helpers. The unused,
  empty upstream `lucidprefs/shell.qml` placeholder is not installed.
- Background update checks and installer-based update actions are disabled.
  The installer UI and Python updater are not installed.
- Lumen's `--portal` and `--portal-off` actions refuse to rewrite portal routing.
  The application launchers also reject `--install`, `--default` and
  `--default-videos`, which would create desktop entries bypassing Nix wrappers.
  No desktop files, default MIME associations, D-Bus services or portal files
  are installed by this package.

Automatic configuration writers and competing agents are off by default. The
following environment variables are **development integration gates**, not a
supported replacement for the missing NixOS/Home Manager integration:

| Gate (enabled only with value `1`) | Boundary |
|---|---|
| `LUCID_MANAGE_APPEARANCE` | Environment/kitty appearance and theme/template scripts |
| `LUCID_MANAGE_HYPRLAND` | Generated monitor, workspace, startup, keybind and window settings |
| `LUCID_MANAGE_WALLPAPER` | Wallpaper script and live wallpaper synchronization |
| `LUCID_MANAGE_IDLE` | Lucid's hypridle management |
| `LUCID_MANAGE_NIGHT_LIGHT` | Scheduled night-light application |
| `LUCID_MANAGE_POLKIT` | Creation/registration of Lucid's polkit agent |
| `LUCID_MANAGE_BLUETOOTH` | Pairing and Bluetooth file-receiving agents |
| `LUCID_ENABLE_LOCKING` | Lock entry points; off until PAM and unlock are validated |

The cursor-plugin builder is always disabled: a future package must use the
exact compositor build rather than compiling a plugin at runtime.

These guards are **not a sandbox**. Lucid still has access to the user's files,
D-Bus services and compositor IPC. Some explicitly requested GUI operations can
change live system settings. This is not yet a comprehensive XDG path conversion:
upstream cache/state paths and parts of the palette helpers still use home-based
paths. Theme/wallpaper helper composition and runtime behavior need further work;
simply enabling the gates is not sufficient to make those features supported.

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
are safe. Those remain separate, explicitly approved runtime validation work.
