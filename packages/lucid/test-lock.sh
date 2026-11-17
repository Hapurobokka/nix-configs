# Sourced only by the bubblewrap test. Passwords here are synthetic fixtures,
# never the host user's password; no authentication-submit IPC is installed.
out=$LUCID_TEST_OUT
jq=$LUCID_TEST_JQ
status_lock() { "$out/bin/lucid" ipc call -- lock status > "/test/lock-$1.json"; }
await_lock() {
    local name=$1 expression=$2
    for i in {1..100}; do
        status_lock "$name"
        "$jq" -e "$expression" "/test/lock-$name.json" >/dev/null && return 0
        sleep 0.05
    done
    return 1
}
type_password() {
    "$LUCID_TEST_KEYBOARD" -s 150 -k Escape -s 300 -d 20 "$1" -s 300 -k Return
}
# Keep a keyboard capability present between individual wtype invocations.
# There is deliberately no physical keyboard in this sandbox; dropping the
# seat's last keyboard between attempts can discard Qt's active input focus.
"$LUCID_TEST_KEYBOARD" -k Escape -s 120000 > /test/keyboard-keeper.log 2>&1 &
keyboard_pid=$!
sleep 0.3
kill -0 "$keyboard_pid"
# Missing policy must not fall back to login or trap a user in an unusable lock.
mv /test/pam/lucid-lock /test/pam/saved
await_lock missing-policy '.enabled and (.pamAvailable | not)'
if "$out/bin/lucid-lock" > /test/missing-lock.log 2>&1; then exit 1; fi
ipc lock lock
status_lock missing-policy-request
"$jq" -e '(.locked | not) and (.secure | not)' /test/lock-missing-policy-request.json
mv /test/pam/saved /test/pam/lucid-lock
await_lock ready '.enabled and .pamAvailable'
# The real Hypridle process receives only synthetic logind signals. Its delay
# lease must be released by an actual compositor lock notification, not a PID.
"$LUCID_TEST_IDLE" -c /test/lock-idle.conf > /test/idle.log 2>&1 &
idle_pid=$!
for i in {1..100}; do grep -q 'inhibit sleep delay' /test/sleep-events.log && break; sleep 0.05; done
grep -q 'inhibit sleep delay' /test/sleep-events.log
"$LUCID_TEST_BUSCTL" --system call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager TestSleep b true
await_lock before-sleep '.locked and .secure'
for i in {1..100}; do grep -q '^released$' /test/sleep-events.log && break; sleep 0.05; done
grep -q '^released$' /test/sleep-events.log
grep -q 'Wayland session got locked' /test/idle.log
ipc lock unlock
"$LUCID_TEST_BUSCTL" --system call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager TestUnlock
sleep 0.4
status_lock external-unlock
"$jq" -e '.locked and .secure and .phase == "idle"' /test/lock-external-unlock.json
# Wrong password and a broken PAM module both keep the real session locked.
type_password definitely-wrong
await_lock wrong-password '.locked and .secure and .phase == "failed"'
printf 'auth required /nonexistent-test-pam.so\n' > /test/pam/lucid-lock
# The field clears itself after a failed attempt.
sleep 0.5
type_password lucid-test-only
await_lock pam-error '.locked and .secure and .phase == "error"'
cp /test/pam/valid /test/pam/lucid-lock
sleep 0.5
# Source reloads are disabled: the pinned QS reload path can briefly unlock.
# A harmless comment in the private source copy must not trigger any reload or
# compositor unlock. A Hyprland configuration reload must also retain the lock.
before=$(grep -c 'Configuration Loaded' /test/lucid.log)
unlocked_before=$(grep -c 'Wayland session got unlocked' /test/idle.log || true)
printf '\n// private lock-state reload test\n' >> /test/lock-source/Lockscreen.qml
"$LUCID_TEST_HYPRCTL" reload
sleep 1
after=$(grep -c 'Configuration Loaded' /test/lucid.log)
[ "$after" = "$before" ]
unlocked_after=$(grep -c 'Wayland session got unlocked' /test/idle.log || true)
[ "$unlocked_after" = "$unlocked_before" ]
await_lock reload-blocked '.locked and .secure'
type_password lucid-test-only
await_lock authenticated '(.locked | not) and (.secure | not)'
"$LUCID_TEST_BUSCTL" --system call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager TestSleep b false
# Exercise the actual manual command, then hotplug a second covered output.
"$out/bin/lucid-lock"
status_lock manual
"$jq" -e '.locked and .secure' /test/lock-manual.json
"$LUCID_TEST_HYPRCTL" output create headless LUCID-LOCK-EXTRA
sleep 0.5
"$LUCID_TEST_HYPRCTL" -j monitors > /test/lock-monitors.json
"$jq" -e 'length >= 2' /test/lock-monitors.json
status_lock hotplug
"$jq" -e '.locked and .secure' /test/lock-hotplug.json
# The newly attached monitor must offer a working password field too.
x=$("$jq" -r '.[] | select(.name == "LUCID-LOCK-EXTRA") | .x + 100' /test/lock-monitors.json)
y=$("$jq" -r '.[] | select(.name == "LUCID-LOCK-EXTRA") | .y + 100' /test/lock-monitors.json)
"$LUCID_TEST_HYPRCTL" dispatch "hl.dsp.cursor.move({x=$x,y=$y})"
type_password lucid-test-only
await_lock hotplug-authenticated '(.locked | not) and (.secure | not)'
"$out/bin/lucid-lock"
# No UI or IPC password bypass may be used for cleanup. Kill this private lock
# client and ensure the compositor keeps its session locked until teardown.
grep -q 'Wayland session got unlocked' /test/idle.log
unlocked=$(grep -c 'Wayland session got unlocked' /test/idle.log || true)
kill -KILL "$shell_pid"
wait "$shell_pid" 2>/dev/null || true
shell_pid=
sleep 0.5
now=$(grep -c 'Wayland session got unlocked' /test/idle.log || true)
[ "$now" = "$unlocked" ]
kill -0 "$idle_pid"
timeout -k 1 3 "$LUCID_TEST_PROBE" > /test/lock-probe.log 2>&1
grep -q 'LOCK_PROBE DENIED' /test/lock-probe.log
printf 'PASS: private PAM, lock notifications, reload blocked/hotplug and fail-closed client crash\n' > /test/locking-passed
