#!/usr/bin/env python3
"""Test a rendered unit/startup guard using only synthetic sockets and private D-Bus."""

import asyncio
import configparser
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape

from dbus_next.aio import MessageBus
from dbus_next.constants import RequestNameReply


guard, unit_file, dbus_daemon = map(Path, sys.argv[1:])
unit = configparser.ConfigParser(interpolation=None, strict=False)
unit.read(unit_file)
assert unit["Unit"]["PartOf"] == "hyprland-session.target"
assert unit["Install"]["WantedBy"] == "hyprland-session.target"
assert unit["Service"]["Type"] == "simple"
assert unit["Service"]["ExecCondition"] == str(guard)
assert unit["Service"]["ExecStart"].endswith("/bin/lucid -n")
print("PASS: rendered service uses the guarded foreground wrapper and Hyprland target")


async def test_guard():
    with tempfile.TemporaryDirectory(prefix="lucid-guard-") as tmp:
        root = Path(tmp)
        config = root / "bus.conf"
        # No standard service directories: even accidental activation cannot
        # contact host services. No host D-Bus address is inherited below.
        config.write_text(f"""<busconfig>
  <type>session</type>
  <listen>unix:tmpdir={escape(tmp)}</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow own="*"/>
    <allow send_destination="*"/>
    <allow receive_sender="*"/>
  </policy>
</busconfig>
""")
        daemon = subprocess.Popen(
            [str(dbus_daemon), "--nofork", f"--config-file={config}", "--print-address=1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        connection = None
        try:
            if not select.select([daemon.stdout], [], [], 5)[0]:
                raise RuntimeError("private D-Bus startup timed out")
            address = daemon.stdout.readline().strip()
            if not address:
                raise RuntimeError("private D-Bus failed to publish an address")
            connection = await MessageBus(bus_address=address).connect()
            environment = {
                "HOME": tmp,
                "LC_ALL": "C",
                "XDG_RUNTIME_DIR": tmp,
                "HYPRLAND_INSTANCE_SIGNATURE": "synthetic-test-instance",
                "WAYLAND_DISPLAY": "synthetic-test-display",
                "DBUS_SESSION_BUS_ADDRESS": address,
            }

            def check(name, expected, overrides=None):
                env = environment | (overrides or {})
                result = subprocess.run(
                    [str(guard)], env=env, capture_output=True, text=True, timeout=5,
                )
                assert result.returncode == expected, (
                    f"{name}: expected exit {expected}, got {result.returncode}: {result.stderr}"
                )
                print(f"PASS: {name}")

            check("missing imported session", 1, {"HYPRLAND_INSTANCE_SIGNATURE": ""})
            check("missing Wayland environment", 1, {"WAYLAND_DISPLAY": ""})
            check("stale compositor socket", 1)
            compositor_socket = root / "hypr/synthetic-test-instance/.socket.sock"
            compositor_socket.parent.mkdir(parents=True)
            compositor_socket.write_text("not a socket")
            check("ordinary file is not a compositor socket", 1)
            compositor_socket.unlink()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as fake_compositor:
                fake_compositor.bind(str(compositor_socket))
                fake_compositor.listen(1)
                check("unavailable private bus fails closed", 1, {
                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path={root}/missing-bus",
                })
                check("unused notification name permits startup", 0)
                owner = await connection.request_name("org.freedesktop.Notifications")
                assert owner == RequestNameReply.PRIMARY_OWNER
                check("existing notification daemon prevents startup", 1)
                await connection.release_name("org.freedesktop.Notifications")
                check("released notification name permits startup", 0)
        finally:
            if connection is not None:
                connection.disconnect()
                await connection.wait_for_disconnect()
            daemon.terminate()
            try:
                daemon.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                daemon.kill()
                daemon.communicate()


asyncio.run(test_guard())
print("No compositor or Lucid GUI was launched; no host-session service was changed.")
