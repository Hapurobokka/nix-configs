"""Bounded, isolated runtime smoke test; never connect to the operator's desktop.

Run from the repo with --prepare to build test dependencies first. By default a
CPU-rendered headless labwc session checks QML loading. --nested-hyprland requires
an explicit render-only GPU node; no card/input devices or host sockets are bound.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--prepare", action="store_true", help="build the package and pinned test tools")
parser.add_argument("--nested-hyprland", action="store_true")
parser.add_argument("--locking", action="store_true", help="synthetic PAM/lock/sleep tests in private Hyprland; never host authentication")
parser.add_argument("--lucidshot", action="store_true", help="test real capture/clipboard and silent recording; requires nested Hyprland")
parser.add_argument("--wallpaper", action="store_true", help="test still-image picker, backend and restoration")
parser.add_argument("--wallpaper-colors", action="store_true", help="also test real shell-only Matugen colors; implies --wallpaper")
parser.add_argument("--render-node", help="explicit /dev/dri/renderD* node; never a card device")
args = parser.parse_args()
if args.wallpaper_colors:
    args.wallpaper = True
if args.locking and not args.nested_hyprland:
    parser.error("--locking requires --nested-hyprland and its isolated render node")
if args.lucidshot and not args.nested_hyprland:
    parser.error("--lucidshot requires --nested-hyprland and its isolated render node")
if args.nested_hyprland != bool(args.render_node):
    parser.error("--nested-hyprland and --render-node must be used together")
if args.render_node and (not re.fullmatch(r"/dev/dri/renderD\d+", args.render_node)
                         or not Path(args.render_node).is_char_device()):
    parser.error("the GPU device must be an existing /dev/dri/renderD* character device")
if args.render_node:
    device = Path(args.render_node).stat().st_rdev
    if os.major(device) != 226 or os.minor(device) < 128:
        parser.error("refusing a device that is not a DRM render node")
repo = Path(__file__).resolve().parents[2]
expression = '''let
  f = builtins.getFlake (toString ./.);
  p = f.inputs.nixpkgs.legacyPackages.x86_64-linux;
in {
  lucid = f.packages.x86_64-linux.lucid;
  inherit (p) bubblewrap bash coreutils findutils dbus labwc hyprland mesa grim quickshell
    awww imagemagick gnugrep jq wl-clipboard ffmpeg;
}'''
if args.lucidshot:
    expression += ' // { drag = p.callPackage ./packages/lucid/test-drag.nix { }; }'
if args.locking:
    expression += ' // { testPam = p.callPackage ./packages/lucid/test-pam.nix { }; lockProbe = p.callPackage ./packages/lucid/test-lock-probe.nix { }; lockKeyboard = p.wtype; lockIdle = p.hypridle; lockSystemd = p.systemd; lockPython = p.python3.withPackages (ps: [ ps.dbus-next ]); }'
if args.prepare:
    subprocess.run(["nix", "build", "--impure", "--no-link", "--no-write-lock-file", "--expr",
                    "builtins.attrValues (" + expression + ")"], cwd=repo, check=True)
paths = json.loads(subprocess.check_output(
    ["nix", "eval", "--offline", "--impure", "--no-write-lock-file", "--json", "--expr",
     "builtins.mapAttrs (_: p: p.outPath) (" + expression + ")"], cwd=repo, text=True))
for name, path in paths.items():
    if not Path(path).is_dir():
        parser.error(f"{name} is not cached; rerun with --prepare")

work = Path(tempfile.mkdtemp(prefix="lucid-runtime-test."))
print("Logs and screenshots:", work, flush=True)
(work / "dbus.conf").write_text('''<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>
<policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>
''')
(work / "labwc-config").mkdir()
(work / "labwc-config/rc.xml").write_text("<labwc_config></labwc_config>\n")
(work / "hyprland.lua").write_text('''hl.config({
  animations = { enabled = false },
  decoration = { blur = { enabled = false } },
  xwayland = { enabled = false },
})
hl.monitor({ output = "", mode = "1280x720@60", position = "auto", scale = 1 })
''')
sh = paths["bash"] + "/bin/bash"
lucid = paths["lucid"] + "/bin/lucid"
hyprctl = paths["hyprland"] + "/bin/hyprctl"
session_timeout = 150 if args.locking else (100 if args.lucidshot else 60)
software = "export QT_QUICK_BACKEND=software" if not args.nested_hyprland else "export QSG_RHI_BACKEND=opengl"
wallpaper_setup = f'''
export LUCID_MANAGE_WALLPAPER=1 LUCID_ENABLE_LIVE_WALLPAPER=0 LUCID_ENABLE_WALLPAPER_COLORS={1 if args.wallpaper_colors else 0}
mkdir -p "$HOME/wallpapers" "$HOME/.cache/quickshell" "$XDG_CONFIG_HOME/lucid/lucidprefs"
printf '{{"seen":"%s"}}' "$(cat {paths['lucid']}/share/lucid/VERSION)" > "$HOME/.cache/quickshell/lucid-updates.json"
cp {paths['lucid']}/share/lucid/assets/fallback.jpg "$HOME/wallpapers/00 startup.jpg"
{paths['imagemagick']}/bin/magick -size 64x64 xc:'#eb6f92' "$HOME/wallpapers/01 selected.png"
printf '%s' "$HOME/wallpapers/00 startup.jpg" > "$HOME/.cache/current_wallpaper"
printf '%s' light > "$HOME/.cache/current_mode"
printf '%s' matugen > "$HOME/.cache/current_theme"
printf '%s' '{{"wallpaperFolder":"/home/test/wallpapers","autoColorMode":true}}' > "$XDG_CONFIG_HOME/lucid/lucidprefs/prefs.json"
''' if args.wallpaper else ""
wallpaper_test = f'''
# The wrapper restored the saved image before the shell loaded.
{paths['awww']}/bin/awww query > /test/wallpaper-restored.log
grep -F '00 startup.jpg' /test/wallpaper-restored.log
if [ "$LUCID_ENABLE_WALLPAPER_COLORS" = 1 ]; then
    cp "$HOME/.cache/quickshell/matugen.json" /test/palette-startup.json
fi
ipc launcher wallpaper
sleep 1
screenshot wallpaper-picker
# Invoke the picker's exact apply function through typed IPC. No physical
# input devices or focus/coordinate-dependent click simulation are needed.
ipc launcher setWallpaper "$HOME/wallpapers/01 selected.png"
for i in {{1..100}}; do
    if [ "$(cat "$HOME/.cache/current_wallpaper")" = "$HOME/wallpapers/01 selected.png" ]; then break; fi
    sleep 0.05
done
test "$(cat "$HOME/.cache/current_wallpaper")" = "$HOME/wallpapers/01 selected.png"
ipc launcher close
sleep 1.5
{paths['awww']}/bin/awww query > /test/wallpaper-selected.log
screenshot wallpaper
if [ "$LUCID_ENABLE_WALLPAPER_COLORS" = 1 ]; then
    cp "$HOME/.cache/quickshell/matugen.json" /test/palette-selected.json
fi
# Simulate service teardown/restart, including its wallpaper daemon.
kill "$shell_pid"; wait "$shell_pid" || true
{paths['awww']}/bin/awww kill
{lucid} >> /test/lucid.log 2>&1 &
shell_pid=$!
sleep 2
kill -0 "$shell_pid"
{paths['awww']}/bin/awww query > /test/wallpaper-restarted.log
screenshot wallpaper-restarted
test "$(cat "$HOME/.cache/current_mode")" = light
test "$(cat "$HOME/.cache/current_theme")" = matugen
if [ "$LUCID_ENABLE_WALLPAPER_COLORS" = 1 ]; then
    cp "$HOME/.cache/quickshell/matugen.json" /test/palette-restarted.json
else
    test ! -e "$HOME/.cache/quickshell/matugen.json"
fi
test ! -e "$HOME/.cache/lucid-colours.want"
''' if args.wallpaper else ""
shot_setup = f'''
export PULSE_SERVER=unix:/run/no-pulse-in-this-test
mkdir -p "$XDG_CONFIG_HOME/lucid/lucidprefs" "$HOME/.cache/quickshell"
prefs="$XDG_CONFIG_HOME/lucid/lucidprefs/prefs.json"
[ -f "$prefs" ] || printf '{{}}' > "$prefs"
{paths['jq']}/bin/jq '. + {{shotFolder:"/home/test/LucidShot captures",shotSaveFile:true,recordFolder:"/home/test/LucidShot recordings",recordCountdown:0,recordEncoder:"software",recordFps:10}}' "$prefs" > "$prefs.tmp"
mv "$prefs.tmp" "$prefs"
printf '{{"seen":"%s"}}' "$(cat {paths['lucid']}/share/lucid/VERSION)" > "$HOME/.cache/quickshell/lucid-updates.json"
''' if args.lucidshot else ""
shot_test = f'''
# All commands below address the private compositor and its virtual output.
folder="$HOME/LucidShot captures"
wait_shots() {{
    for i in {{1..100}}; do
        n=$(find "$folder" -name '*.png' 2>/dev/null | wc -l)
        [ "$n" -ge "$1" ] && return 0
        sleep 0.05
    done
    return 1
}}
clipboard() {{
    for i in {{1..100}}; do
        if timeout -k 1 2 {paths['wl-clipboard']}/bin/wl-paste --type image/png > "/test/$1.tmp" 2>> /test/clipboard.log; then
            size=$({paths['imagemagick']}/bin/magick identify -format '%wx%h' "/test/$1.tmp" 2>/dev/null || true)
            if [ "$size" = "$2" ]; then mv "/test/$1.tmp" "/test/$1.png"; return 0; fi
        fi
        sleep 0.05
    done
    return 1
}}
status() {{ {lucid} ipc call -- snap status > "/test/shot-$1.json"; }}
wait_overlay() {{
    for i in {{1..100}}; do
        status "$1"
        {paths['jq']}/bin/jq -e '.open and .phase == "select" and .frame == [1280,720]' "/test/shot-$1.json" >/dev/null && return 0
        sleep 0.05
    done
    return 1
}}
ipc screenshot full
wait_shots 1
clipboard shot-full-clipboard 1280x720
cp "$folder"/*.png /test/shot-full.png
# Keep a known, real bundled-app window at stable coordinates.
{hyprctl} -j clients > /test/shot-clients.json
address=$({paths['jq']}/bin/jq -er '[.[] | select(.class == "lucid.clock")][0].address' /test/shot-clients.json)
{hyprctl} dispatch "hl.dsp.window.float({{action='set',window='address:$address'}})"
{hyprctl} dispatch "hl.dsp.window.resize({{x=640,y=400,window='address:$address'}})"
{hyprctl} dispatch "hl.dsp.window.move({{x=200,y=150,window='address:$address'}})"
{hyprctl} dispatch "hl.dsp.focus({{window='address:$address'}})"
sleep 0.5
{hyprctl} -j clients | {paths['jq']}/bin/jq --arg a "$address" '.[] | select(.address == $a)' > /test/shot-window-client.json
window_size=$({paths['jq']}/bin/jq -r '.size | map(tostring) | join("x")' /test/shot-window-client.json)
ipc snap region
wait_overlay region
screenshot shot-region-overlay
cp "$XDG_RUNTIME_DIR/lucid-shot"/freeze-*.png /test/shot-region-frozen.png
{paths['drag'] if args.lucidshot else ''}/bin/wlrctl pointer move 300 250
wait_shots 2
clipboard shot-region 240x120
{paths['imagemagick']}/bin/magick /test/shot-region-frozen.png -crop 240x120+300+250 +repage /test/shot-region-expected.png
status region-done
sleep 0.4
{hyprctl} dispatch "hl.dsp.focus({{window='address:$address'}})"
ipc snap window
wait_overlay window
screenshot shot-window-overlay
{paths['drag'] if args.lucidshot else ''}/bin/wlrctl pointer click left
wait_shots 3
clipboard shot-window "$window_size"
status window-done
ipc snap close
# No audio server/device is available; test only CPU-encoded private video.
ipc recorder start
sleep 1
{lucid} ipc call -- recorder status > /test/shot-recorder-start.json
for x in 600 620 640 660; do
    {hyprctl} dispatch "hl.dsp.cursor.move({{x=$x,y=450}})"
    sleep 0.3
done
ipc recorder stop
for i in {{1..100}}; do
    {lucid} ipc call -- recorder status > /test/shot-recorder-done.json
    {paths['jq']}/bin/jq -e '.state == "idle"' /test/shot-recorder-done.json >/dev/null && break
    sleep 0.05
done
video=$({paths['jq']}/bin/jq -er '.file | select(length > 0)' /test/shot-recorder-done.json)
{paths['ffmpeg']}/bin/ffprobe -v error -show_streams -show_format -of json "$video" > /test/shot-recording.json
''' if args.lucidshot else ""
locking_setup = ""
if args.locking:
    (work / "pam").mkdir()
    policy = f'auth required {paths["testPam"]}/lib/security/pam_lucid_test.so\n'
    (work / "pam/lucid-lock").write_text(policy)
    (work / "pam/valid").write_text(policy)
    shutil.copyfile(repo / "packages/lucid/test-logind.py", work / "test-logind.py")
    shutil.copyfile(repo / "packages/lucid/test-lock.sh", work / "test-lock.sh")
    # Only a comment is added for real file-watcher reload testing. Mount the
    # disposable copy over the package's QML path, never modify the Nix store.
    shutil.copytree(Path(paths["lucid"]) / "share/lucid", work / "lock-source")
    (work / "lock-source/Lockscreen.qml").chmod(0o600)
    (work / "lock-idle.conf").write_text(f'general {{\nlock_cmd = {paths["lucid"]}/bin/lucid-lock\nbefore_sleep_cmd = {paths["lucid"]}/bin/lucid-lock\ninhibit_sleep = 3\n}}\n')
    locking_setup = f'''
export LUCID_ENABLE_LOCKING=1 DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"
export LUCID_TEST_OUT={paths['lucid']} LUCID_TEST_JQ={paths['jq']}/bin/jq
export LUCID_TEST_KEYBOARD={paths['lockKeyboard']}/bin/wtype LUCID_TEST_IDLE={paths['lockIdle']}/bin/hypridle
export LUCID_TEST_HYPRCTL={hyprctl} LUCID_TEST_PROBE={paths['lockProbe']}/bin/lock-probe
export LUCID_TEST_BUSCTL={paths['lockSystemd']}/bin/busctl
{paths['lockPython']}/bin/python /test/test-logind.py > /test/logind.log 2>&1 &
for i in {{1..100}}; do [ -f /test/logind-ready ] && break; sleep 0.05; done
test -f /test/logind-ready
'''
(work / "app-test.sh").write_text(f'''#!{sh}
set -eu
# labwc closes stdin for autostart children; wl-clipboard requires open stdio.
exec </dev/null
export QT_QPA_PLATFORM=wayland LUCID_RHI_BACKEND=opengl
{software}
shell_pid=
finish() {{
    code=$?
    trap - EXIT
    if [ -n "${{keyboard_pid:-}}" ]; then kill "$keyboard_pid" 2>/dev/null || true; fi
    for app in lumen lens clock; do
        QS_APP_ID=lucid.$app {paths['quickshell']}/bin/qs kill -p {paths['lucid']}/share/lucid/"$app.qml" >/dev/null 2>&1 || true
    done
    if [ -n "$shell_pid" ]; then kill "$shell_pid" 2>/dev/null || true; wait "$shell_pid" 2>/dev/null || true; fi
    printf '%s\\n' "$code" > /test/status
    cp -a "$HOME" /test/home-snapshot
    if [ -d "$XDG_RUNTIME_DIR/hypr" ]; then
        cp "$XDG_RUNTIME_DIR"/hypr/*/hyprland.log /test/hyprland-runtime.log 2>/dev/null || true
    fi
    exit "$code"
}}
trap finish EXIT
# Non-default positions force the center actions to make observable writes.
mkdir -p "$XDG_CONFIG_HOME/lucid/lucidmoji" "$XDG_CONFIG_HOME/lucid/lucidkeys"
printf '%s\\n' '{{"panelX":123,"panelY":45,"skinTone":1}}' > "$XDG_CONFIG_HOME/lucid/lucidmoji/state.json"
printf '%s\\n' '{{"panelX":100,"panelY":30,"keySize":40}}' > "$XDG_CONFIG_HOME/lucid/lucidkeys/state.json"
{wallpaper_setup}
{shot_setup}
{locking_setup}
{lucid} > /test/lucid.log 2>&1 &
shell_pid=$!
sleep 2
kill -0 "$shell_pid"
ipc() {{
    printf 'IPC %s\\n' "$*" >> /test/ipc.log
    timeout -k 1 5 {lucid} ipc call -- "$@" >> /test/ipc.log 2>&1
}}
screenshot() {{ {paths['grim']}/bin/grim "/test/$1.png" >> /test/capture.log 2>&1; }}
screenshot shell
if [ "${{LUCID_ENABLE_LOCKING:-0}}" != 1 ]; then
    ipc lock lock
    {lucid} ipc call -- lock status > /test/lock-disabled.json
    {paths['jq']}/bin/jq -e '(.enabled | not) and (.locked | not) and (.secure | not)' /test/lock-disabled.json >/dev/null
fi
ipc launcher open
sleep 1
screenshot launcher
ipc launcher close
ipc settings general
sleep 1
screenshot settings
ipc settings dock
sleep 0.5
ipc settings environment
sleep 0.5
ipc settings close
ipc moji emoji
sleep 0.5
ipc moji center
sleep 0.5
screenshot emoji
ipc moji close
ipc keyboard open
sleep 0.5
ipc keyboard bigger
ipc keyboard center
sleep 0.5
screenshot keyboard
ipc keyboard close
{wallpaper_test}
for app in lumen lens clock; do
    case "$app" in
        lumen) argument="$HOME" ;;
        lens) argument={paths['lucid']}/share/lucid/assets/fallback.jpg ;;
        clock) argument=timer ;;
    esac
    {paths['lucid']}/bin/lucid-"$app" "$argument" > /test/"$app-launcher.log" 2>&1
    sleep 1
    {paths['quickshell']}/bin/qs list --all > /test/"$app-instances.log" 2>&1 || true
    find "$XDG_RUNTIME_DIR/quickshell" -maxdepth 4 -printf '%y %p %l\\n' >> /test/"$app-instances.log"
    QS_APP_ID=lucid.$app {paths['quickshell']}/bin/qs log -p {paths['lucid']}/share/lucid/"$app.qml" --no-color > /test/"$app.log" 2>&1
    QS_APP_ID=lucid.$app {paths['quickshell']}/bin/qs ipc -p {paths['lucid']}/share/lucid/"$app.qml" call -- "$app" count > /test/"$app-count.log" 2>&1
    count=$(cat /test/"$app-count.log")
    test "$count" -ge 1
    screenshot "$app"
done
{shot_test}
sleep 1
kill -0 "$shell_pid"
if [ "${{LUCID_MANAGE_WALLPAPER:-0}}" = 1 ]; then
    test -f "$XDG_CONFIG_HOME/lucid/luciddocks/wallpaper.json"
else
    test ! -e "$XDG_CONFIG_HOME/lucid/luciddocks/wallpaper.json"
fi
test -f "$XDG_CONFIG_HOME/lucid/lucidmoji/state.json"
test -f "$XDG_CONFIG_HOME/lucid/lucidkeys/state.json"
for owned in hypr kitty gtk-3.0 gtk-4.0 qt6ct fontconfig xdg-desktop-portal; do
    # GIO may create an empty bookmarks directory when a file manager starts.
    # Accept that, but never a file, symlink or populated managed config tree.
    if [ -e "$XDG_CONFIG_HOME/$owned" ]; then
        test ! -L "$XDG_CONFIG_HOME/$owned"
        test -d "$XDG_CONFIG_HOME/$owned"
        test -z "$(find "$XDG_CONFIG_HOME/$owned" -mindepth 1 -print -quit)"
    fi
done
test ! -e "$HOME/.gtkrc-2.0"
test ! -e "$XDG_DATA_HOME/applications"
test ! -e "$XDG_DATA_HOME/dbus-1"
{'source /test/test-lock.sh' if args.locking else ''}
''')
(work / "app-test.sh").chmod(0o755)
(work / "start-hypr.sh").write_text(f'''#!{sh}
export HYPRLAND_NO_RT=1 HYPRLAND_NO_SD_NOTIFY=1
XDG_CURRENT_DESKTOP=Hyprland {paths['hyprland']}/bin/Hyprland --config /test/hyprland.lua > /test/hyprland.log 2>&1 &
hpid=$!
trap 'kill "$hpid" 2>/dev/null || true' EXIT
for i in {{1..100}}; do
    for sock in "$XDG_RUNTIME_DIR"/hypr/*/.socket.sock; do
        [ -S "$sock" ] || continue
        nested_display=
        for way in "$XDG_RUNTIME_DIR"/wayland-*; do
            if [ -S "$way" ] && [ "$way" != "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
                nested_display=${{way##*/}}
            fi
        done
        [ -n "$nested_display" ] || continue
        sig=${{sock%/.socket.sock}}
        export HYPRLAND_INSTANCE_SIGNATURE=${{sig##*/}} WAYLAND_DISPLAY=$nested_display XDG_CURRENT_DESKTOP=Hyprland
        {hyprctl} output create headless LUCID-TEST > /test/output-create.log 2>&1 || exit 1
        sleep 1
        {hyprctl} -j monitors > /test/monitors.json
        /test/app-test.sh
        code=$?
        kill "$hpid" 2>/dev/null || true
        wait "$hpid" 2>/dev/null || true
        exit "$code"
    done
    kill -0 "$hpid" 2>/dev/null || break
    sleep 0.1
done
printf 'Nested Hyprland did not become ready\\n' >&2
exit 1
''')
(work / "start-hypr.sh").chmod(0o755)
gpu_environment = ""
if args.nested_hyprland:
    gpu_environment = (f"export WLR_RENDERER=gles2 WLR_RENDER_DRM_DEVICE={shlex.quote(args.render_node)} "
                       f"LIBGL_DRIVERS_PATH={paths['mesa']}/lib/dri "
                       f"GBM_BACKENDS_PATH={paths['mesa']}/lib/gbm "
                       f"__EGL_VENDOR_LIBRARY_FILENAMES={paths['mesa']}/share/glvnd/egl_vendor.d/50_mesa.json")
session = "/test/start-hypr.sh" if args.nested_hyprland else "/test/app-test.sh"
(work / "run.sh").write_text(f'''set -eu
test ! -e /home/hapu
test ! -e /run/user
test ! -e /run/dbus/system_bus_socket
for device in /dev/dri/card* /dev/input/*; do test ! -e "$device"; done
mkdir -p /run/test; chmod 700 /run/test
export XDG_RUNTIME_DIR=/run/test
export XDG_CONFIG_HOME="$HOME/.config" XDG_CACHE_HOME="$HOME/.cache"
export XDG_DATA_HOME="$HOME/.local/share" XDG_STATE_HOME="$HOME/.local/state"
export XDG_CONFIG_DIRS=/test/no-system-config
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/run/no-system-bus
export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 WLR_RENDERER=pixman
{gpu_environment}
timeout -s TERM -k 3 {session_timeout} {paths['labwc']}/bin/labwc -C /test/labwc-config -S {session} > /test/labwc.log 2>&1
''')
command = [paths["bubblewrap"] + "/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
           "--ro-bind", "/nix/store", "/nix/store", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--tmpfs", "/run", "--dir", "/home/test",
           "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
           "--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", "/etc/os-release", "/etc/os-release",
           "--bind", str(work), "/test"]
if args.nested_hyprland:
    command.extend(["--ro-bind", "/sys", "/sys", "--dev-bind", args.render_node, args.render_node])
if args.locking:
    command.extend(["--ro-bind", str(work / "pam"), "/etc/pam.d",
                    "--ro-bind", str(work / "lock-source"), paths["lucid"] + "/share/lucid",
                    "--dir", "/bin", "--symlink", paths["bash"] + "/bin/sh", "/bin/sh"])
command.extend(["--clearenv", "--setenv", "HOME", "/home/test", "--setenv", "USER", "hapu",
                "--setenv", "LC_ALL", "C.UTF-8", "--setenv", "PATH",
                ":".join(paths[name] + "/bin" for name in ["coreutils", "findutils", "dbus", "gnugrep"]),
                "--", paths["dbus"] + "/bin/dbus-run-session", "--config-file=/test/dbus.conf",
                "--dbus-daemon=" + paths["dbus"] + "/bin/dbus-daemon", "--", sh, "/test/run.sh"])
try:
    result = subprocess.run(command, capture_output=True, text=True, timeout=session_timeout + 10)
except subprocess.TimeoutExpired:
    print("FAIL: sandbox exceeded its time limit; logs retained at", work)
    sys.exit(1)
log = work / "lucid.log"
text = re.sub(r"\x1b\[[0-9;]*m", "", log.read_text()) if log.exists() else ""
failures = []
status = work / "status"
if result.returncode or not status.exists() or status.read_text().strip() != "0":
    failures.append("private session/IPC/state test did not complete successfully")
if "Configuration Loaded" not in text:
    failures.append("configuration did not load")
try:
    config = work / "home-snapshot/.config/lucid"
    moji = json.loads((config / "lucidmoji/state.json").read_text())
    keyboard = json.loads((config / "lucidkeys/state.json").read_text())
    if moji.get("panelX") != -1 or moji.get("panelY") != -1 or moji.get("skinTone") != 1:
        failures.append("emoji position changes did not persist or clobbered other preferences")
    if keyboard.get("panelX") != -1 or keyboard.get("panelY") != -1 or keyboard.get("keySize", 0) <= 40:
        failures.append("keyboard size/position changes did not persist")
except (OSError, ValueError) as error:
    failures.append(f"could not read persisted test state: {error}")
for name in ["lucid", "lumen", "lens", "clock"]:
    log_path = work / f"{name}.log"
    if not log_path.exists():
        failures.append(f"{name} did not produce a runtime log")
        continue
    log_text = re.sub(r"\x1b\[[0-9;]*m", "", log_path.read_text())
    if "Configuration Loaded" not in log_text:
        failures.append(f"{name} configuration did not load")
    for line in log_text.splitlines():
        if any(marker in line for marker in ["ReferenceError", "TypeError", "Failed to load configuration",
                                            "is not installed", "Cannot assign", "Binding loop detected"]):
            failures.append(f"{name}: {line}")
        if "Write of " in line and "failed:" in line:
            failures.append(f"{name}: {line}")
if args.wallpaper:
    for name in ["wallpaper.png", "wallpaper-restarted.png"]:
        image = work / name
        if not image.exists():
            failures.append(f"missing wallpaper screenshot: {name}")
            continue
        pixel = subprocess.run([paths["imagemagick"] + "/bin/magick", str(image),
                                "-format", "%[pixel:p{5,5}]", "info:"],
                               capture_output=True, text=True)
        channels = [int(c) for c in re.findall(r"\d+", pixel.stdout)[:3]]
        if pixel.returncode or len(channels) != 3 or any(abs(a - b) > 2 for a, b in zip(channels, [235, 111, 146])):
            failures.append(f"wallpaper was not visibly selected/restored in {name}: {pixel.stdout}")
if args.locking:
    if not (work / "locking-passed").exists():
        failures.append("private lock/PAM/suspend bridge tests did not complete")
    try:
        for name in ["before-sleep", "external-unlock", "wrong-password", "pam-error", "reload-blocked", "manual", "hotplug"]:
            state = json.loads((work / f"lock-{name}.json").read_text())
            if not state["locked"] or not state["secure"]:
                failures.append(f"locker was not compositor-secured at {name}")
        state = json.loads((work / "lock-authenticated.json").read_text())
        if state["secure"] or state["locked"]:
            failures.append("synthetic correct password did not unlock")
    except (OSError, ValueError, KeyError) as error:
        failures.append(f"could not validate lock artifacts: {error}")
if args.lucidshot:
    try:
        region = json.loads((work / "shot-region.json").read_text())
        window = json.loads((work / "shot-window.json").read_text())
        client = json.loads((work / "shot-window-client.json").read_text())
        for state, target in [(region, "region"), (window, "window")]:
            if not state["open"] or state["target"] != target or state["frame"] != [1280, 720]:
                failures.append(f"LucidShot {target} overlay did not freeze the private output")
        done = json.loads((work / "shot-window-done.json").read_text())
        if done["selection"] != client["at"] + client["size"]:
            failures.append("window selection did not match the actual app geometry")
        captures = list((work / "home-snapshot/LucidShot captures").glob("*.png"))
        if len(captures) != 3:
            failures.append(f"expected three unique saved captures, got {len(captures)}")
        pairs = [(work / "shot-full.png", work / "shot-full-clipboard.png"),
                 (work / "shot-region-expected.png", work / "shot-region.png")]
        for saved in captures:
            result_size = subprocess.check_output([paths["imagemagick"] + "/bin/magick", "identify", "-format", "%wx%h", str(saved)], text=True)
            target = {"1280x720": "shot-full-clipboard.png", "240x120": "shot-region.png",
                      "x".join(map(str, client["size"])): "shot-window.png"}.get(result_size)
            if not target:
                failures.append(f"unexpected capture dimensions: {result_size}")
            else:
                pairs.append((saved, work / target))
        for left, right in pairs:
            comparison = subprocess.run([paths["imagemagick"] + "/bin/magick", "compare", "-metric", "AE", str(left), str(right), "null:"], capture_output=True, text=True)
            if comparison.returncode:
                failures.append(f"capture/clipboard pixel mismatch: {left.name} versus {right.name}: {comparison.stderr}")
        recording = json.loads((work / "shot-recording.json").read_text())
        streams = recording["streams"]
        videos = [s for s in streams if s["codec_type"] == "video"]
        if len(videos) != 1 or videos[0]["codec_name"] != "h264" or [videos[0]["width"], videos[0]["height"]] != [1280, 720]:
            failures.append("recording did not produce a full-output H.264 stream")
        if float(recording["format"]["duration"]) < 0.1 or any(s["codec_type"] == "audio" for s in streams):
            failures.append("private recording was empty or unexpectedly contained audio")
        stopped = json.loads((work / "shot-recorder-done.json").read_text())
        if stopped["state"] != "idle":
            failures.append("recorder did not stop cleanly")
        video = work / "home-snapshot" / Path(stopped["file"]).relative_to("/home/test")
        decoded = subprocess.run([paths["ffmpeg"] + "/bin/ffmpeg", "-v", "error", "-i", str(video), "-f", "null", "-"], capture_output=True, text=True)
        if decoded.returncode:
            failures.append("recorded video could not be decoded: " + decoded.stderr[-500:])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        failures.append(f"could not validate LucidShot artifacts: {error}")
if args.wallpaper_colors:
    try:
        first, selected, restored = [json.loads((work / f"palette-{stage}.json").read_text())
                                     for stage in ["startup", "selected", "restarted"]]
        if first["primary"] == selected["primary"]:
            failures.append("Matugen colors did not change with the selected wallpaper")
        if selected != restored or selected["source_color"].lower() != "#eb6f92":
            failures.append("Matugen palette was not derived/restored from the selected image")
    except (OSError, ValueError, KeyError) as error:
        failures.append(f"could not validate Matugen palette snapshots: {error}")
if failures:
    print("FAIL:")
    for failure in failures[:20]:
        print("-", failure)
    print(result.stdout + result.stderr)
    for name in ["ipc.log", "capture.log", "lumen-count.log", "lens-count.log", "clock-count.log", "labwc.log"]:
        path = work / name
        if path.exists():
            print(name + ":", "\n".join(path.read_text().splitlines()[-6:]))
    sys.exit(1)
print("PASS: shell loaded; launcher, settings, emoji and keyboard IPC worked.")
if args.locking:
    print("PASS: synthetic PAM password success/failures, rejected external unlocks, before-sleep lock notification, blocked source reload/hotplug and fail-closed client crash.")
print("PASS: Lumen, Lens and Clock loaded and opened windows in the private session.")
print("PASS: mutable state persisted outside the store; no managed desktop settings were written.")
if args.wallpaper_colors:
    print("PASS: real Matugen shell colors followed the image and survived cold restoration; mode and app settings stayed unchanged.")
elif args.wallpaper:
    print("PASS: picker's wallpaper apply path and cold-daemon restoration rendered the expected image; palette/mode stayed unchanged.")
if args.lucidshot:
    print("PASS: real full/region/window capture, frozen-frame crop and PNG clipboard pixels match; silent H.264 recording decodes.")
print("Screenshots:", ", ".join(path.name for path in sorted(work.glob("*.png"))))
if args.locking:
    print("Real-account authentication, actual sleep, host system services and physical outputs were deliberately unavailable.")
else:
    print("System services, network, audio, locking and physical outputs were deliberately unavailable.")
