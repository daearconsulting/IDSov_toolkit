# Maintainer-only PyInstaller directory build. No runtime downloads or host Python.
import json
import os
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

source = Path(os.environ["IDSOV_BUILD_SOURCE"])
metadata = []
for name in json.loads(os.environ["IDSOV_BUILD_DISTRIBUTIONS"]):
    metadata += copy_metadata(name)
a = Analysis(
    [str(Path(SPECPATH)/"engine_entry.py")], pathex=[str(source)],
    binaries=[], datas=metadata,
    hiddenimports=[],
    excludes=["geopandas", "shapely", "scipy", "matplotlib", "openpyxl",
              "IPython", "jupyter", "pytest", "tkinter"],
    noarchive=False,
)
Path(os.environ["IDSOV_BINARY_ORIGINS"]).write_text(json.dumps(a.binaries))
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="idsov-engine",
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=True)
collect = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="IDSov")
