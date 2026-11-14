#!/usr/bin/env python3
"""Derive only Lucid's palette; never load user Matugen templates or hooks."""

import fcntl
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def atomic_write(path, data):
    if path.exists() and path.read_text() == data:
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        f.write(data)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    if os.environ.get("LUCID_ENABLE_WALLPAPER_COLORS") != "1":
        return
    image = Path(sys.argv[1])
    cache = Path.home() / ".cache"
    output = cache / "quickshell/matugen.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    lib = Path(os.environ["LUCID_LIB_DIR"])
    prefs_root = Path(os.environ.get("LUCID_CONFIG_HOME") or
                      Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lucid")
    try:
        prefs = json.loads((prefs_root / "lucidprefs/prefs.json").read_text())
        if not isinstance(prefs, dict):
            prefs = {}
    except (OSError, ValueError):
        prefs = {}
    scheme = prefs.get("matugenScheme", "scheme-tonal-spot")
    if not isinstance(scheme, str) or scheme not in {"scheme-tonal-spot", "scheme-content", "scheme-expressive",
                      "scheme-fidelity", "scheme-fruit-salad", "scheme-monochrome",
                      "scheme-neutral", "scheme-rainbow", "scheme-vibrant"}:
        scheme = "scheme-tonal-spot"
    try:
        contrast = float(prefs.get("matugenContrast", 0))
        if not math.isfinite(contrast) or not -1 <= contrast <= 1:
            contrast = 0
    except (ValueError, TypeError):
        contrast = 0
    try:
        index = int(prefs.get("matugenSourceIndex", 0))
        if prefs.get("matugenSourceImage") != str(image) or not 0 <= index <= 4:
            index = 0
    except (ValueError, TypeError):
        index = 0
    try:
        mode = (cache / "current_mode").read_text().strip()
    except OSError:
        mode = "dark"
    if mode not in {"dark", "light"}:
        mode = "dark"

    # Serialize generation and discard requests superseded by a newer wallpaper.
    with (cache / "lucid-shell-palette.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = cache / "current_wallpaper"
        if current.read_text().rstrip("\n") != str(image):
            return
        with tempfile.TemporaryDirectory(prefix="lucid-matugen.", dir=output.parent) as work:
            config = Path(work) / "config.toml"
            config.write_text("[config]\n[templates]\n")
            command = ["matugen", "-c", str(config), "image", str(image), "-m", mode,
                       "-t", scheme, "--contrast", str(contrast), "--dry-run",
                       "--json", "hex", "--source-color-index"]
            result = subprocess.run(command + [str(index), "-q"], capture_output=True, text=True, timeout=60)
            if result.returncode and index:
                result = subprocess.run(command + ["0", "-q"], capture_output=True, text=True, timeout=60)
            if result.returncode:
                raise ValueError("Matugen failed: " + result.stderr.strip())
            colors = json.loads(result.stdout)["colors"]
        template = json.loads((lib / "support/matugen/templates/quickshell-colors.json").read_text())
        palette = {}
        for key, value in template.items():
            role = re.fullmatch(r"\{\{colors\.([a-z_]+)\.default\.hex\}\}", value)
            if not role:
                raise ValueError("unsupported shell palette template field: " + key)
            color = colors[role[1]]["default"]["color"]
            if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValueError("invalid Matugen color for " + key)
            palette[key] = color
        if current.read_text().rstrip("\n") != str(image):
            return
        atomic_write(output, json.dumps(palette, indent=2, sort_keys=True) + "\n")
        atomic_write(cache / "current_theme", "matugen")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        print("Lucid shell palette: " + str(error), file=sys.stderr)
        sys.exit(1)
