#!/usr/bin/env python3
"""Build a QGIS-installable plugin ZIP from the repository."""
import configparser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "igeat_ulb"
metadata = configparser.ConfigParser(interpolation=None)
metadata.read(PLUGIN / "metadata.txt", encoding="utf-8")
version = metadata["general"]["version"]
if not version or "/" in version or "\\" in version:
    raise ValueError("Invalid metadata version")
out = ROOT / "dist" / f"igeat-ulb-{version}.zip"
out.parent.mkdir(exist_ok=True)
required = ("metadata.txt", "__init__.py", "logo_igeat.png", "logo_gravitr.png", "data/examples.gpkg")
for name in required:
    if not (PLUGIN / name).is_file():
        raise FileNotFoundError(name)
with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
    for path in sorted(PLUGIN.rglob("*")):
        relative = path.relative_to(PLUGIN)
        if not path.is_file() or path.is_symlink():
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if path.name.endswith((".pyc", ".pyo", ".gpkg-wal", ".gpkg-shm")):
            continue
        archive.write(path, path.relative_to(ROOT).as_posix())
with ZipFile(out) as archive:
    assert archive.testzip() is None
print(out.relative_to(ROOT))
