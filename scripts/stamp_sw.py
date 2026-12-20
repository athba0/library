#!/usr/bin/env python3
"""Fill in the service worker's file list and version before the site is deployed.

site/sw.js keeps a copy of the site on the visitor's phone so that it opens offline
(see docs/SITE_SPEC.md, "Offline"). It needs the list of files to keep and a version
that changes whenever any of them does. GitHub Actions runs this on the deploy copy:

    python3 scripts/stamp_sw.py site

The committed sw.js stays unstamped ('dev', no files), so a local preview keeps
nothing and always shows the files on disk. Running it twice gives the same result.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

# Not kept up front: the worker itself, and the downloaded covers (about 180 files),
# which the worker keeps as they are seen instead.
SKIP_DIRS = {"covers"}
SKIP_FILES = {"sw.js"}

VERSION_LINE = re.compile(r"^const VERSION = .*;$", re.M)
FILES_LINE = re.compile(r"^const FILES = .*;$", re.M)


def site_files(site: Path) -> list[str]:
    files = []
    for path in sorted(site.rglob("*")):
        rel = path.relative_to(site)
        if not path.is_file() or rel.parts[0] in SKIP_DIRS or rel.as_posix() in SKIP_FILES:
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue  # .DS_Store and the like
        files.append(rel.as_posix())
    return files


def version_of(site: Path, files: list[str]) -> str:
    digest = hashlib.sha256()
    for name in files:
        digest.update(name.encode() + b"\0" + (site / name).read_bytes() + b"\0")
    return digest.hexdigest()[:12]


def stamp(site: Path) -> tuple[str, list[str]]:
    worker = site / "sw.js"
    source = worker.read_text(encoding="utf-8")
    if len(VERSION_LINE.findall(source)) != 1 or len(FILES_LINE.findall(source)) != 1:
        raise SystemExit("sw.js must have exactly one 'const VERSION = …;' and one 'const FILES = …;' line")
    files = site_files(site)
    version = version_of(site, files)
    source = VERSION_LINE.sub(lambda _: f"const VERSION = '{version}';", source)
    source = FILES_LINE.sub(lambda _: f"const FILES = {json.dumps(files)};", source)
    worker.write_text(source, encoding="utf-8")
    return version, files


def main() -> None:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    version, files = stamp(site)
    size = sum((site / f).stat().st_size for f in files)
    print(f"sw.js stamped: version {version}, {len(files)} files, {size / 1e6:.1f} MB kept offline.")


if __name__ == "__main__":
    main()
