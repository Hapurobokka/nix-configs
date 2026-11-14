"""Static/source and mocked-launcher checks; never start QML or desktop services.

Usage: python3 packages/lucid/test-port.py /path/to/unmodified/pinned/source
"""

import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

package = Path(__file__).resolve().parent
source = Path(sys.argv.pop(1)).resolve()
already_patched = "--patched" in sys.argv
if already_patched:
    sys.argv.remove("--patched")


class PortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="lucid-port-tests.")
        cls.base = Path(cls.temp.name)
        cls.prefix = cls.base / "package"
        cls.lib = cls.prefix / "share/lucid"
        shutil.copytree(source, cls.lib)
        if not already_patched:
            subprocess.run([sys.executable, str(package / "patch-source.py"), str(cls.lib)],
                           check=True, capture_output=True, text=True)
        cls.launcher = cls.prefix / "launcher"
        cls.launcher.write_text((package / "launcher.sh").read_text()
                                .replace("@out@", str(cls.prefix))
                                .replace("@version@", "test-version")
                                .replace("@bash@/bin/bash", shutil.which("bash")))
        (cls.prefix / "libexec").mkdir()
        (cls.prefix / "libexec/lucid-check-runtime.py").write_text('print("mock runtime checker")\n')
        cls.fakebin = cls.base / "bin"
        cls.fakebin.mkdir()
        for name in ["qs", "quickshell"]:
            command = cls.fakebin / name
            command.write_text('#!' + shutil.which("bash")
                               + '\nprintf "%s\\0" "$@" > "$LUCID_TEST_LOG"\n')
            command.chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=self.base, prefix="home."))
        self.config = self.home / "custom-config"
        self.log = self.home / "command.log"
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.config),
                        XDG_RUNTIME_DIR=str(self.home), LUCID_TEST_LOG=str(self.log),
                        PATH=str(self.fakebin) + os.pathsep + os.environ["PATH"],
                        QSG_RHI_BACKEND="opengl")
        for key in list(self.env):
            if key.startswith("LUCID_MANAGE_") or key == "LUCID_ENABLE_LOCKING":
                del self.env[key]

    def launch(self, *args):
        return subprocess.run(["bash", str(self.launcher), *args], env=self.env,
                              capture_output=True, text=True)

    def test_help_and_version_do_not_launch_or_write(self):
        for app in ["shell", "lumen", "lens", "clock"]:
            for option in ["--help", "--version"]:
                result = self.launch(app, option)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(self.config.exists())
                self.assertFalse(self.log.exists())

    def test_runtime_check_dispatch_does_not_launch_or_write(self):
        result = self.launch("shell", "--check-runtime")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mock runtime checker", result.stdout)
        self.assertFalse(self.config.exists())
        self.assertFalse(self.log.exists())

    def test_explain_does_not_launch_or_write(self):
        result = self.launch("shell", "--explain")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("backend:", result.stdout)
        self.assertFalse(self.config.exists())
        self.assertFalse(self.log.exists())

    def test_self_registration_is_disabled(self):
        for app in ["lumen", "lens", "clock"]:
            for option in ["--install", "--default", "--default-videos"]:
                result = self.launch(app, option)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("declaratively", result.stderr)
        self.assertFalse(self.config.exists())
        self.assertFalse((self.home / ".local/share/applications").exists())
        self.assertFalse(self.log.exists())

    def test_ipc_addresses_the_packaged_shell_and_preserves_arguments(self):
        result = self.launch("shell", "ipc", "call", "--", "example", "with spaces")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.log.read_bytes().split(b"\0")[:-1]
        self.assertEqual(args, [b"ipc", b"-p", os.fsencode(self.lib / "shell.qml"),
                                b"call", b"--", b"example", b"with spaces"])
        self.assertFalse(self.config.exists())

    def test_shell_launcher_uses_store_code_and_xdg_preferences(self):
        # Quickshell is replaced by a recorder: no QML or services are started.
        result = self.launch("shell", "--no-duplicate")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.log.read_bytes().split(b"\0")[:-1]
        self.assertEqual(args, [b"-p", os.fsencode(self.lib / "shell.qml"), b"--no-duplicate"])
        for directory in ["lucidprefs", "lucidbar", "lucidwidgets", "luciddesktop",
                          "luciddocks", "lucidmoji", "lucidkeys"]:
            self.assertTrue((self.config / "lucid" / directory).is_dir())
        self.assertFalse((self.home / ".config/quickshell").exists())

    def test_portal_switches_refuse_to_change_routing(self):
        for option in ["--portal", "--portal-off"]:
            result = self.launch("lumen", option)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("managed by NixOS", result.stderr)
        self.assertFalse((self.config / "xdg-desktop-portal").exists())
        self.assertFalse(self.log.exists())

    def test_mutating_theme_scripts_are_disabled_by_default(self):
        for name in ["apply-theme.sh", "apply-colour.sh", "set-mode.sh", "render-templates.sh",
                     "sync-starship.sh", "sync-sddm.sh", "setup-zen.sh"]:
            result = subprocess.run(["bash", str(self.lib / "support/lucid" / name)],
                                    env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, name)
            self.assertIn("disabled", result.stderr, name)
        self.assertFalse((self.home / ".config").exists())

    def test_relative_state_readers_and_writers_use_user_config(self):
        for name, relative in [
            ("lucidwidgets/ShortcutsWidget.qml", "luciddocks/pinned.json"),
            ("lucidbar/Mpris.qml", "lucidbar/mpris_shazam.json"),
            ("lucidmoji/Moji.qml", "lucidmoji/state.json"),
            ("lucidmoji/Moji.qml", "lucidmoji/config.json"),
            ("luciddocks/Dock.qml", "luciddocks/usage.json"),
            ("luciddocks/Dock.qml", "luciddocks/wallpaper.json"),
            ("luciddocks/Dock.qml", "luciddocks/pinned.json"),
            ("lucidkeys/Keyboard.qml", "lucidkeys/state.json"),
        ]:
            self.assertIn('Quickshell.env("LUCID_CONFIG_HOME") + "/' + relative + '"',
                          (self.lib / name).read_text())
        # Read-only datasets must not be relocated with user preferences.
        self.assertIn('Qt.resolvedUrl("./emoji.json")',
                      (self.lib / "lucidmoji/Moji.qml").read_text())

    def test_app_launchers_detach_before_quickshell_initializes(self):
        for app in ["lumen", "lens", "clock"]:
            text = (self.lib / f"lucid{app}/{app}").read_text()
            self.assertIn('setsid qs -p "$entry" -n 9>&- &>/dev/null &', text)
            self.assertNotIn('qs -p "$entry" -n -d', text)

    def test_polkit_connections_target_the_optional_loader_item(self):
        text = (self.lib / "Polkit.qml").read_text()
        self.assertIn("target: agentLoader.item", text)
        self.assertNotIn("target: agent\n", text)
        self.assertNotIn("agent.flow", text)

    def test_source_syntax_and_immutable_helper_paths(self):
        for path in self.lib.rglob("*.py"):
            ast.parse(path.read_text(), filename=str(path))
        scripts = list(self.lib.rglob("*.sh")) + [self.lib / f"lucid{app}/{app}"
                                                  for app in ["lumen", "lens", "clock"]]
        for path in scripts:
            result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        for name in ["Theme.qml", "lucidbar/Theme.qml", "Prefs.qml", "Alarms.qml", "Agenda.qml",
                     "Chrono.qml", "Widgets.qml", "DesktopIcons.qml", "lucidlumen/Lumen.qml"]:
            text = (self.lib / name).read_text()
            self.assertIn('Quickshell.env("LUCID_CONFIG_HOME")', text, name)
            self.assertNotIn('"/.config/quickshell/', text, name)
        updates = (self.lib / "Updates.qml").read_text()
        for signature in ["function check() {", "function checkBeta() {", "function launch(source) {"]:
            self.assertIn(signature + '\n        // Updated through Nix, never through the Arch installer.\n        return;', updates)


if __name__ == "__main__":
    unittest.main()
