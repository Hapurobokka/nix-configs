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
        mocks = {
            "awww": '''case "$1" in
query) [[ ${LUCID_TEST_START_DAEMON:-0} != 1 || -e "$LUCID_TEST_READY" ]] ;;
img) printf '%s\\0' "$@" >> "$LUCID_TEST_WALL_LOG"; [[ ${LUCID_TEST_WALL_FAIL:-0} != 1 ]] ;;
*) exit 2 ;;
esac
''',
            "awww-daemon": 'touch "$LUCID_TEST_READY"\n',
            "hyprctl": '''if [[ ${2:-} == -j ]]; then printf '[]';
elif [[ -n ${LUCID_TEST_OUTPUTS:-} ]]; then printf 'Monitor LUCID-TEST (ID 0):\\n'; fi
''',
            "magick": "printf '101018'\n",
            "matugen": 'touch "$LUCID_TEST_FORBIDDEN"; exit 97\n',
            "wal": 'touch "$LUCID_TEST_FORBIDDEN"; exit 97\n',
        }
        for name, body in mocks.items():
            command = cls.fakebin / name
            command.write_text('#!' + shutil.which("bash") + '\n' + body)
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
        self.env.update(LUCID_TEST_WALL_LOG=str(self.home / "wallpaper.log"),
                        LUCID_TEST_READY=str(self.home / "daemon-ready"),
                        LUCID_TEST_FORBIDDEN=str(self.home / "forbidden-theme-call"))
        for key in list(self.env):
            if key.startswith(("LUCID_MANAGE_", "LUCID_ENABLE_")):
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

    def wallpaper(self, *args):
        return subprocess.run(["bash", str(self.lib / "support/wallpaper/set-wallpaper.sh"), *args],
                              env=self.env, capture_output=True, text=True)

    def wallpaper_fixture(self):
        self.env["LUCID_MANAGE_WALLPAPER"] = "1"
        self.env["LUCID_CONFIG_HOME"] = str(self.config / "lucid")
        image = self.home / "a wallpaper with spaces.jpg"
        image.write_bytes(b"mock image; decoding is tested in the private compositor")
        cache = self.home / ".cache"
        cache.mkdir()
        (cache / "current_mode").write_text("light")
        (cache / "current_theme").write_text("matugen")
        (cache / "quickshell").mkdir()
        (cache / "quickshell/matugen.json").write_text('{"sentinel":true}')
        for name in ["kitty/kitty.conf", "gtk-3.0/settings.ini", "hypr/hyprland.lua"]:
            path = self.config / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("managed settings sentinel")
        return image, cache

    def test_wallpaper_management_is_disabled_without_opt_in(self):
        result = self.wallpaper(str(self.home / "anything.jpg"))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("disabled", result.stderr)
        self.assertFalse((self.home / ".cache").exists())

    def test_static_wallpaper_changes_without_palette_or_application_writes(self):
        image, cache = self.wallpaper_fixture()
        self.env["LUCID_MANAGE_APPEARANCE"] = "1"  # Even explicit opt-ins cannot couple these stages.
        result = self.wallpaper(str(image), "auto")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((cache / "current_wallpaper").read_text(), str(image))
        self.assertEqual((cache / "current_live_wallpaper").read_text(), "\n" + str(image) + "\n")
        self.assertEqual((cache / "current_mode").read_text(), "light")
        self.assertEqual((cache / "current_theme").read_text(), "matugen")
        self.assertEqual((cache / "quickshell/matugen.json").read_text(), '{"sentinel":true}')
        self.assertFalse(Path(self.env["LUCID_TEST_FORBIDDEN"]).exists())
        self.assertFalse((cache / "lucid-colours.want").exists())
        for name in ["kitty/kitty.conf", "gtk-3.0/settings.ini", "hypr/hyprland.lua"]:
            self.assertEqual((self.config / name).read_text(), "managed settings sentinel")
        args = Path(self.env["LUCID_TEST_WALL_LOG"]).read_bytes().split(b"\0")[:-1]
        self.assertEqual(args[:2], [b"img", os.fsencode(image)])

    def test_wallpaper_restore_handles_missing_and_saved_images(self):
        self.env["LUCID_MANAGE_WALLPAPER"] = "1"
        self.assertEqual(self.wallpaper("--restore").returncode, 0)
        self.assertFalse(Path(self.env["LUCID_TEST_WALL_LOG"]).exists())
        image, cache = self.wallpaper_fixture()
        (cache / "current_wallpaper").write_text(str(image))
        self.assertEqual(self.wallpaper("--restore").returncode, 0)
        image.unlink()
        result = self.wallpaper("--restore")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unavailable", result.stderr)

    def test_shell_restores_wallpaper_only_after_explicit_opt_in(self):
        image, cache = self.wallpaper_fixture()
        (cache / "current_wallpaper").write_text(str(image))
        result = self.launch("shell", "--no-duplicate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(Path(self.env["LUCID_TEST_WALL_LOG"]).exists())
        self.assertTrue(self.log.exists())
        self.assertEqual((cache / "current_mode").read_text(), "light")

    def test_wallpaper_daemon_readiness_and_failed_apply(self):
        image, cache = self.wallpaper_fixture()
        self.env["LUCID_TEST_START_DAEMON"] = "1"
        result = self.wallpaper(str(image))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(Path(self.env["LUCID_TEST_READY"]).exists())
        (cache / "current_wallpaper").write_text("previous image")
        self.env["LUCID_TEST_WALL_FAIL"] = "1"
        result = self.wallpaper(str(image))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((cache / "current_wallpaper").read_text(), "previous image")

    def test_wallpaper_output_rules_use_xdg_config_and_keep_transitions(self):
        image, cache = self.wallpaper_fixture()
        directory = self.config / "lucid"
        directory.mkdir()
        (directory / "wallpaper-outputs.conf").write_text("LUCID-TEST --resize fit\n")
        (directory / "wallpaper-transition.conf").write_text("TYPE=wipe\nDURATION=0.2\nANGLE=90\n")
        self.env["LUCID_CONFIG_HOME"] = str(directory)
        self.env["LUCID_TEST_OUTPUTS"] = "1"
        result = self.wallpaper(str(image))
        self.assertEqual(result.returncode, 0, result.stderr)
        args = Path(self.env["LUCID_TEST_WALL_LOG"]).read_bytes().split(b"\0")[:-1]
        for value in [b"LUCID-TEST", b"wipe", b"0.2", b"90", b"fit"]:
            self.assertIn(value, args)

    def test_wallpaper_ipc_uses_the_guarded_picker_apply_path(self):
        dock = (self.lib / "luciddocks/Dock.qml").read_text()
        self.assertIn('function setWallpaper(path: string): void {\n            dockWindow.applyWallpaper(path);', dock)
        self.assertIn('function applyWallpaper(path, origin) {\n        // Nix owns this integration until explicitly enabled.\n        if (Quickshell.env("LUCID_MANAGE_WALLPAPER") !== "1")', dock)

    def test_video_wallpapers_and_players_stay_disabled(self):
        image, cache = self.wallpaper_fixture()
        video = image.with_suffix(".mp4")
        video.write_bytes(b"mock video")
        result = self.wallpaper(str(video))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("video wallpapers are not supported", result.stderr)
        self.assertFalse((cache / "current_wallpaper").exists())
        live = (self.lib / "LiveWall.qml").read_text()
        self.assertEqual(live.count('Quickshell.env("LUCID_ENABLE_LIVE_WALLPAPER")'), 2)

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
