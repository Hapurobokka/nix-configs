"""Real Matugen tests with temporary homes; no GUI or application commands."""

import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

parser = argparse.ArgumentParser()
parser.add_argument("lib", type=Path)
parser.add_argument("--matugen", required=True, type=Path)
args, remaining = parser.parse_known_args()
lib = args.lib.resolve()
matugen = args.matugen.resolve()
helper = Path(__file__).with_name("wallpaper-palette.py")
if (lib / "support/lucid/wallpaper-palette.py").exists():
    helper = lib / "support/lucid/wallpaper-palette.py"


def image(path, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress((b"\0" + bytes(rgb) * 16) * 16)) + chunk(b"IEND", b""))


class PaletteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lucid-palette-test.")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.cache = self.home / ".cache"
        self.cache.mkdir()
        self.picture = self.home / "wallpaper with spaces.png"
        image(self.picture, (42, 138, 74))
        (self.cache / "current_wallpaper").write_text(str(self.picture))
        (self.cache / "current_mode").write_text("light")
        (self.cache / "current_theme").write_text("static-theme")
        self.output = self.cache / "quickshell/matugen.json"
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"),
                        XDG_CACHE_HOME=str(self.cache), LUCID_CONFIG_HOME=str(self.home / ".config/lucid"),
                        LUCID_LIB_DIR=str(lib), LUCID_ENABLE_WALLPAPER_COLORS="1",
                        LUCID_MANAGE_APPEARANCE="1", PATH=str(matugen.parent))
        self.managed = {}
        for rel in ["kitty/kitty.conf", "gtk-3.0/settings.ini", "hypr/hyprland.conf", "starship.toml"]:
            p = self.home / ".config" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("declarative sentinel: " + rel)
            self.managed[p] = p.read_bytes()

    def tearDown(self):
        for path, data in self.managed.items():
            self.assertEqual(path.read_bytes(), data, str(path))

    def run_helper(self, expected=0, picture=None):
        p = subprocess.run([sys.executable, str(helper), str(picture or self.picture)],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, expected, p.stderr)
        return p

    def fake_matugen(self, body):
        directory = self.home / "fake-bin"
        directory.mkdir()
        command = directory / "matugen"
        command.write_text("#!" + sys.executable + "\n" + body)
        command.chmod(0o755)
        self.env["PATH"] = str(directory)

    def old_palette(self):
        self.output.parent.mkdir()
        self.output.write_text("previous palette")

    def test_disabled_is_no_op(self):
        self.env["LUCID_ENABLE_WALLPAPER_COLORS"] = "0"
        self.run_helper()
        self.assertFalse(self.output.parent.exists())
        self.assertEqual((self.cache / "current_theme").read_text(), "static-theme")

    def test_real_matugen_generates_only_valid_shell_colors(self):
        self.run_helper()
        palette = json.loads(self.output.read_text())
        template = json.loads((lib / "support/matugen/templates/quickshell-colors.json").read_text())
        self.assertEqual(set(palette), set(template))
        for value in palette.values():
            self.assertRegex(value, r"^#[0-9a-fA-F]{6}$")
        self.assertEqual(palette["source_color"].lower(), "#2a8a4a")
        self.assertEqual((self.cache / "current_theme").read_text(), "matugen")
        self.assertEqual((self.cache / "current_mode").read_text(), "light")
        self.assertFalse(list(self.output.parent.glob("lucid-matugen.*")))

    def test_user_templates_hooks_and_invalid_config_are_ignored(self):
        config = self.home / ".config/matugen/config.toml"
        config.parent.mkdir()
        marker = self.home / "HOOK-MUST-NOT-RUN"
        config.write_text('[config]\n[templates.poison]\ninput_path="missing"\n'
                          + 'output_path=' + json.dumps(str(marker)) + '\npost_hook="touch ' + str(marker) + '"\n')
        original = config.read_bytes()
        self.run_helper()
        self.assertFalse(marker.exists())
        self.assertEqual(config.read_bytes(), original)
        config.write_text("THIS IS NOT VALID TOML")
        self.run_helper()
        self.assertEqual(config.read_text(), "THIS IS NOT VALID TOML")

    def test_new_wallpaper_changes_palette(self):
        self.run_helper()
        first = json.loads(self.output.read_text())
        pink = self.home / "pink.png"
        image(pink, (235, 111, 146))
        (self.cache / "current_wallpaper").write_text(str(pink))
        self.run_helper(picture=pink)
        second = json.loads(self.output.read_text())
        self.assertEqual(second["source_color"].lower(), "#eb6f92")
        self.assertNotEqual(first["primary"], second["primary"])

    def test_mode_is_used_but_never_overwritten(self):
        surfaces = []
        for mode in ["light", "dark"]:
            (self.cache / "current_mode").write_text(mode)
            self.run_helper()
            surfaces.append(json.loads(self.output.read_text())["surface"])
            self.assertEqual((self.cache / "current_mode").read_text(), mode)
        self.assertNotEqual(*surfaces)

    def test_invalid_preferences_fall_back_safely(self):
        prefs = Path(self.env["LUCID_CONFIG_HOME"]) / "lucidprefs/prefs.json"
        prefs.parent.mkdir(parents=True)
        for data in ['[]', '{bad json', '{"matugenScheme":[],"matugenContrast":"nan","matugenSourceIndex":100}']:
            prefs.write_text(data)
            self.run_helper()
            self.assertIn("primary", json.loads(self.output.read_text()))

    def test_scheme_contrast_and_unavailable_source_index(self):
        prefs = Path(self.env["LUCID_CONFIG_HOME"]) / "lucidprefs/prefs.json"
        prefs.parent.mkdir(parents=True)
        prefs.write_text(json.dumps({"matugenScheme": "scheme-monochrome", "matugenContrast": 1,
                                     "matugenSourceImage": str(self.picture), "matugenSourceIndex": 4}))
        self.run_helper()
        primary = json.loads(self.output.read_text())["primary"].lower()
        self.assertEqual(primary[1:3], primary[3:5])
        self.assertEqual(primary[3:5], primary[5:7])

    def test_failure_preserves_previous_palette_and_theme(self):
        self.old_palette()
        self.fake_matugen("import sys\nsys.exit(9)\n")
        self.run_helper(expected=1)
        self.assertEqual(self.output.read_text(), "previous palette")
        self.assertEqual((self.cache / "current_theme").read_text(), "static-theme")

    def test_bad_json_preserves_previous_palette(self):
        self.old_palette()
        self.fake_matugen('print("{}")\n')
        self.run_helper(expected=1)
        self.assertEqual(self.output.read_text(), "previous palette")

    def test_superseded_wallpaper_is_skipped(self):
        (self.cache / "current_wallpaper").write_text("/a/newer/wallpaper.png")
        self.fake_matugen("import sys\nsys.exit(99)\n")
        self.run_helper()
        self.assertFalse(self.output.exists())
        self.assertEqual((self.cache / "current_theme").read_text(), "static-theme")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *remaining])
