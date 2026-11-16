{ wlrctl }:
# Test-only virtual pointer: no uinput, host input devices or host display.
# Reuse the pinned protocol client to perform one real 240x120 region drag.
wlrctl.overrideAttrs (old: {
  pname = "lucidshot-test-pointer";
  postPatch = (old.postPatch or "") + ''
    substituteInPlace pointer.c \
      --replace-fail '#include <assert.h>' '#define _POSIX_C_SOURCE 200809L
#include <assert.h>' \
      --replace-fail '#include "wlr-virtual-pointer-unstable-v1-client-protocol.h"' \
        '#include "wlr-virtual-pointer-unstable-v1-client-protocol.h"
#include <time.h>
static void test_pause(struct wlrctl *state) {
    struct timespec delay = { .tv_sec = 0, .tv_nsec = 20000000 };
    wl_display_roundtrip(state->display);
    nanosleep(&delay, NULL);
}' \
      --replace-fail 'pointer_move(cmd->device, cmd->dx, cmd->dy);' \
        'pointer_move(cmd->device, wl_fixed_from_int(-10000), wl_fixed_from_int(-10000));
        test_pause(state);
        pointer_move(cmd->device, cmd->dx, cmd->dy);
        test_pause(state);
        pointer_press(cmd->device, BTN_LEFT);
        test_pause(state);
        for (int i = 0; i < 12; i++) {
            pointer_move(cmd->device, wl_fixed_from_int(20), wl_fixed_from_int(10));
            test_pause(state);
        }
        pointer_release(cmd->device, BTN_LEFT);' \
      --replace-fail 'pointer_press(cmd->device, cmd->button);' \
        'pointer_move(cmd->device, wl_fixed_from_int(-10000), wl_fixed_from_int(-10000));
        test_pause(state);
        pointer_move(cmd->device, wl_fixed_from_int(400), wl_fixed_from_int(300));
        test_pause(state);
        pointer_press(cmd->device, cmd->button);
        test_pause(state);'
  '';
})
