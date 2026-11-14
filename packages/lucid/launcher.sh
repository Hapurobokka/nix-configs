#!@bash@/bin/bash
set -euo pipefail

app=${1:?missing application selector}
shift
export LUCID_LIB_DIR='@out@/share/lucid'
export LUCID_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/lucid"

case ${1:-} in
    --version)
        printf 'Lucid %s (initial Nix port)\n' '@version@'
        exit 0
        ;;
    --check-runtime)
        exec python3 '@out@/libexec/lucid-check-runtime.py'
        ;;
    --help)
        cat <<'HELP'
Lucid — initial Nix package; no desktop integration is enabled automatically.

lucid [Quickshell options]    Start the shell (requires a Hyprland session).
lucid ipc [IPC arguments]     Address this package's shell explicitly.
lucid --explain               Explain the graphics backend without launching.
lucid --check-runtime         Check libraries and QML without starting the shell.
lucid-{lumen,lens,clock}      Open a bundled application.

--help and --version do not start Quickshell or create configuration files.
Do not run the shell alongside another notification/status shell.
Desktop-management functions and locking are gated pending NixOS/Home Manager
integration. See packages/lucid/README.md before testing this initial port.
HELP
        exit 0
        ;;
esac

if [[ $app == shell && ${1:-} == ipc ]]; then
    shift
    exec qs ipc -p "$LUCID_LIB_DIR/shell.qml" "$@"
fi

# NixOS exposes the selected graphics drivers through /run/opengl-driver,
# rather than the /usr/share paths probed by the upstream launcher.
export LUCID_VULKAN_ICD_DIR="${LUCID_VULKAN_ICD_DIR:-/run/opengl-driver/share/vulkan/icd.d}"
export LUCID_EGL_VENDOR_DIR="${LUCID_EGL_VENDOR_DIR:-/run/opengl-driver/share/glvnd/egl_vendor.d}"

if [[ $app == shell && ${1:-} == --explain ]]; then
    exec "$LUCID_LIB_DIR/support/lucid/launch-shell.sh" --explain
fi

# Upstream's self-registration writes desktop entries pointing at unwrapped
# scripts. Desktop entries and MIME defaults belong in Home Manager instead.
if [[ $app != shell ]]; then
    for arg in "$@"; do
        case $arg in
            --install|--default|--default-videos)
                printf 'Lucid desktop entries and MIME defaults must be managed declaratively.\n' >&2
                exit 1
                ;;
        esac
    done
fi

mkdir -p "$LUCID_CONFIG_HOME"/{lucidprefs,lucidbar,lucidwidgets,luciddesktop,luciddocks,lucidmoji,lucidkeys}
case $app in
    shell)
        if [[ ${LUCID_MANAGE_WALLPAPER:-0} == 1 ]]; then
            "$LUCID_LIB_DIR/support/wallpaper/set-wallpaper.sh" --restore \
                || printf 'Lucid: saved wallpaper could not be restored; continuing shell startup.\n' >&2
        fi
        exec "$LUCID_LIB_DIR/support/lucid/launch-shell.sh" -p "$LUCID_LIB_DIR/shell.qml" "$@"
        ;;
    lumen|lens|clock)
        exec "$LUCID_LIB_DIR/lucid$app/$app" "$@"
        ;;
    *)
        printf 'Unknown Lucid application: %s\n' "$app" >&2
        exit 2
        ;;
esac
