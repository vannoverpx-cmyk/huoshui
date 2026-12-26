"""Opt-in USGS data example. No API key. Run with the installed wheel."""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from huoshui import core

URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
LIMIT = 8 * 1024 * 1024


def exercise(raw):
    if len(raw) > LIMIT:
        raise ValueError("feed too large")
    doc = json.loads(raw)
    if doc.get("type") != "FeatureCollection" or not isinstance(
        doc.get("features"), list
    ):
        raise ValueError("expected a GeoJSON collection")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "incoming"
        source.mkdir()
        name = "day.geojson"
        (source / name).write_bytes(raw)
        vault = root / "vault"
        core.init(source, vault)
        first = core.sync(vault)
        repeat = core.sync(vault)
        core.history(vault, verify=True)
        core.restore(vault, root / "copy", key=first["snapshot"])
        if (
            repeat["status"] != "unchanged"
            or repeat["stored_bytes"] != 0
            or (root / "copy" / name).read_bytes() != raw
        ):
            raise RuntimeError("snapshot verification failed")
        return dict(
            features=len(doc["features"]),
            bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
            reused=True,
            restored=True,
        )


if __name__ == "__main__":
    if sys.argv[1:] != ["--fetch"]:
        raise SystemExit(
            "Use --fetch to contact USGS and run the temporary local demo."
        )
    with urllib.request.urlopen(URL, timeout=30) as response:
        if response.geturl() != URL:
            raise SystemExit("unexpected feed URL")
        print(json.dumps(exercise(response.read(LIMIT + 1))))
