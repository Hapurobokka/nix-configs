{ stdenv, wayland, wayland-protocols, wayland-scanner, pkg-config }:
# Private-test protocol probe: request a lock but never send unlock_and_destroy.
# A denied request after the original client dies proves the compositor retained
# its lock. If the desktop were unlocked, this probe would not receive Finished.
stdenv.mkDerivation {
  pname = "lucid-lock-test-probe";
  version = "1";
  dontUnpack = true;
  nativeBuildInputs = [ wayland-scanner pkg-config ];
  buildInputs = [ wayland ];
  buildPhase = ''
    xml=${wayland-protocols}/share/wayland-protocols/staging/ext-session-lock/ext-session-lock-v1.xml
    wayland-scanner client-header "$xml" protocol.h
    wayland-scanner private-code "$xml" protocol.c
    cat > probe.c <<'EOF'
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>
#include "protocol.h"
static struct ext_session_lock_manager_v1 *manager;
static int done;
static int denied;
static void global(void *data, struct wl_registry *registry, uint32_t name, const char *interface, uint32_t version) {
    if (strcmp(interface, ext_session_lock_manager_v1_interface.name) == 0)
        manager = wl_registry_bind(registry, name, &ext_session_lock_manager_v1_interface, 1);
}
static void removed(void *data, struct wl_registry *registry, uint32_t name) {}
static void locked(void *data, struct ext_session_lock_v1 *lock) { done = 1; }
static void finished(void *data, struct ext_session_lock_v1 *lock) { done = 1; denied = 1; }
int main(void) {
    if (!getenv("HOME") || strcmp(getenv("HOME"), "/home/test") != 0) return 2;
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) return 3;
    struct wl_registry *registry = wl_display_get_registry(display);
    const struct wl_registry_listener registry_listener = {global, removed};
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);
    if (!manager) return 4;
    struct ext_session_lock_v1 *lock = ext_session_lock_manager_v1_lock(manager);
    const struct ext_session_lock_v1_listener listener = {locked, finished};
    ext_session_lock_v1_add_listener(lock, &listener, NULL);
    while (!done && wl_display_dispatch(display) != -1) {}
    puts(denied ? "LOCK_PROBE DENIED" : "LOCK_PROBE UNEXPECTED");
    wl_display_disconnect(display);
    return denied ? 0 : 1;
}
EOF
    $CC probe.c protocol.c $(pkg-config --cflags --libs wayland-client) -o lock-probe
  '';
  installPhase = ''
    mkdir -p "$out/bin"
    cp lock-probe "$out/bin/"
  '';
}
