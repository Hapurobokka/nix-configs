#!/usr/bin/env python3
"""List launcher desktop files, NUL-delimited, in XDG precedence order.

Keep the upstream top-level-only scan and metadata parser. Follow Nix profile,
application-directory and desktop-file symlinks without resolving away names.
"""

import os
from pathlib import Path
import sys

home = Path.home()
data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
if not data_home.is_absolute():
    data_home = home / ".local/share"
data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
roots = [data_home / "applications"]
roots += [Path(value) / "applications" for value in data_dirs.split(":")
          if value and Path(value).is_absolute()]
# Retain upstream export-directory support when these are not in XDG_DATA_DIRS.
roots += [home / ".local/share/flatpak/exports/share/applications",
          Path("/var/lib/flatpak/exports/share/applications"),
          Path("/var/lib/snapd/desktop/applications")]

seen = set()
for root in roots:
    try:
        entries = sorted(root.iterdir())
    except OSError:
        continue
    for path in entries:
        try:
            if not path.name.endswith(".desktop") or path.name in seen or not path.is_file():
                continue
        except OSError:
            continue
        # Mark before metadata filtering: Hidden/NoDisplay user overrides must
        # suppress an identically named lower-priority entry, not resurrect it.
        seen.add(path.name)
        sys.stdout.buffer.write(os.fsencode(path) + b"\0")
