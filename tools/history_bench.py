"""Synthetic catalogs and retention. Requires HuoShui 0.2.0."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from huoshui import core


class Catalog:
    def index(self):
        item = dict(sha256=hashlib.sha256(b"ok").hexdigest(), size=2)
        return {f"item{i:06}.txt": item.copy() for i in range(100000)}, []

    def copy_to(self, name, output):
        output.write(b"ok")

    def confirm(self):
        pass


def run():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        src = root / "series"
        src.mkdir()
        vault = root / "history"
        core.init(src, vault)
        (src / "fixed").write_bytes(bytes(1048576))
        for week in range(52):
            (src / "weekly").write_bytes(bytes([week + 1]) * 4096)
            rec = core.sync(vault)
            if week == 0:
                first = rec["snapshot"]
        core.history(vault, verify=True)
        core.restore(vault, root / "restore", key=first)
        assert (root / "restore" / "weekly").read_bytes() == bytes([1]) * 4096
        stored = sum(p.stat().st_size for p in (vault / "objects").iterdir())
        assert stored == 1048576 + 52 * 4096
        print("52 revisions, first restored, object bytes", stored, flush=True)
        catalog = root / "catalog"
        core.init(src, catalog)
        start = perf_counter()
        result = core.capture(catalog, Catalog())
        assert result["files"] == 100000 and result["stored_bytes"] == 2
        print(
            "100000 index entries, one unique object, seconds",
            round(perf_counter() - start, 3),
        )


if __name__ == "__main__":
    run()
