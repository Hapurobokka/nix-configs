"""Check installed runtime dependencies and QML without loading a desktop shell.

Only Python library imports, QML import scanning and bytecode compilation run.
No QML components, window system, compositor IPC or desktop services are started.
"""

import importlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

root = Path(os.environ["LUCID_LIB_DIR"])
errors = []

commands = [
    "python3", "bash", "sh", "jq", "curl", "bsdtar", "openssl", "qrencode",
    "systemctl", "busctl", "timedatectl", "udisksctl", "smartctl", "zenity",
    "rsvg-convert", "gio", "nmcli", "bluetoothctl", "pactl", "paplay", "wpctl",
    "pw-play", "brightnessctl", "faillock", "upower", "hyprctl", "hyprpicker", "grim",
    "wf-recorder", "ffmpeg", "wl-copy", "wl-paste", "wtype", "cliphist",
    "tesseract", "magick", "cava", "songrec", "notify-send", "xdg-open",
    "xdg-terminal-exec", "inotifywait", "ffmpegthumbnailer", "jpegtran", "exiv2",
    "fastfetch", "qs", "quickshell", "awww", "awww-daemon", "matugen",
]
missing_commands = [name for name in commands if shutil.which(name) is None]
for name in missing_commands:
    errors.append(f"Missing runtime executable: {name}")
print(f"Helper commands: {len(commands) - len(missing_commands)}/{len(commands)} available")

for name in ["PIL", "numpy", "fontTools", "cairo", "gi"]:
    try:
        importlib.import_module(name)
    except Exception as error:
        errors.append(f"Python {name}: {error}")

try:
    import gi
    for namespace, version in [("Gio", "2.0"), ("GLib", "2.0"),
                               ("GdkPixbuf", "2.0"), ("Rsvg", "2.0")]:
        gi.require_version(namespace, version)
        importlib.import_module(f"gi.repository.{namespace}")
    from gi.repository import Gio
    schemas = Gio.SettingsSchemaSource.get_default()
    if schemas is None or schemas.lookup("org.gnome.desktop.interface", True) is None:
        errors.append("GSettings: org.gnome.desktop.interface schema not found")
except Exception as error:
    errors.append(f"GObject introspection: {error}")

# Run the on-screen keyboard's actual layout helper without loading QML.
try:
    keymap = subprocess.run(
        [sys.executable, str(root / "lucidkeys/keymap.py"), "evdev", "pc105", "us,de", "", ""],
        capture_output=True, text=True, check=True, timeout=10,
    )
    layouts = json.loads(keymap.stdout)["layouts"]
    if [(layout["code"], layout["keys"]["AD06"][0]["c"]) for layout in layouts] != [
        ("us", "y"), ("de", "z"),
    ]:
        errors.append("On-screen keyboard: US and German layouts did not produce Y and Z")
except subprocess.CalledProcessError as error:
    errors.append(f"On-screen keyboard: {error.stderr.strip()}")
except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as error:
    errors.append(f"On-screen keyboard: {error}")

for code in ("de", "es", "ru", "tr"):
    try:
        catalogue = json.loads((root / "i18n" / f"{code}.json").read_text())
        if not catalogue["_meta"]["name"]:
            errors.append(f"Translation catalogue {code}: missing language name")
    except (OSError, ValueError, KeyError) as error:
        errors.append(f"Translation catalogue {code}: {error}")

paths = []
for variable in ["NIXPKGS_QT6_QML_IMPORT_PATH", "QML_IMPORT_PATH", "QML2_IMPORT_PATH"]:
    paths.extend(path for path in os.environ.get(variable, "").split(os.pathsep) if path)
paths = list(dict.fromkeys(paths))
command = ["@qmlimportscanner@", "-rootPath", str(root)]
for path in paths:
    command.extend(["-importPath", path])
result = subprocess.run(command, capture_output=True, text=True)
try:
    modules = json.loads(result.stdout)
except ValueError:
    modules = []
    errors.append(f"QML scanner: invalid output (exit {result.returncode}): {result.stderr[:500]}")
if result.returncode:
    errors.append(f"QML scanner exited {result.returncode}: {result.stderr[:500]}")
resolved = {module["name"] for module in modules
            if module.get("type") == "module" and module.get("path")}
files = sorted(root.rglob("*.qml"))
required = set()
local = set()
for path in files:
    source = path.read_text()
    for script in re.findall(r'^import\s+"([^"\n]+\.js)"', source, re.MULTILINE):
        if not (path.parent / script).is_file():
            errors.append(f"Missing JS import {script} in {path.relative_to(root)}")
    for name in re.findall(r"^import\s+([A-Za-z_]\w*(?:\.\w+)*)", source, re.MULTILINE):
        if name == "qs" or name.startswith("qs."):
            local.add(name)
            directory = root.joinpath(*name.split(".")[1:])
            if not directory.is_dir():
                errors.append(f"Missing Quickshell-local import {name} in {path.relative_to(root)}")
        else:
            required.add(name)
for name in sorted(required - resolved):
    errors.append(f"Unresolved external QML import: {name}")
print(f"QML imports: {len(required)} external modules, {len(local)} Quickshell-local namespaces")

# --only-bytecode checks QML/JS syntax without constructing any QML objects.
# Import/type resolution above is separate: bytecode compilation is not a
# substitute for a later isolated run of the actual components.
failed = []
with tempfile.TemporaryDirectory(prefix="lucid-qml-check.") as temporary:
    for index, path in enumerate(files):
        result = subprocess.run(
            ["@qmlcachegen@", "--only-bytecode", "--bare", "-o",
             str(Path(temporary) / f"{index}.qmlc"), str(path)],
            capture_output=True, text=True,
        )
        if result.returncode:
            failed.append((str(path.relative_to(root)), result.stderr.strip()))
print(f"QML syntax: {len(files) - len(failed)}/{len(files)} files passed")
for name, message in failed:
    errors.append(f"{name}: {message}")

if errors:
    print("Runtime checks failed:", file=sys.stderr)
    for error in errors:
        print(f"- {error}", file=sys.stderr)
    sys.exit(1)
print("Helper commands, Python/GI libraries, GSettings schema, keyboard layouts, translations, QML imports and QML syntax checks passed.")
print("No QML components or desktop services were started; live behavior is not validated.")
