"""Create synthetic readings and recover the original after a same-size edit."""

from pathlib import Path
from tempfile import TemporaryDirectory

from huoshui import core

with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    src, vault = root / "sensors", root / "archive"
    src.mkdir()
    readings = src / "station.csv"
    readings.write_bytes(b"hour,mm\n10,08\n")
    core.init(src, vault)
    first = core.sync(vault)
    readings.write_bytes(b"hour,mm\n10,09\n")
    print(core.sync(vault)["changes"])
    core.restore(vault, root / "replay", key=first["snapshot"])
    print((root / "replay" / "station.csv").read_text(encoding="utf-8"))
