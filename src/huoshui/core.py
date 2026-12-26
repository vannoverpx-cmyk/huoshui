"""Snapshot protocol: publish immutable data first, replace HEAD last."""

import os
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from .remote import (
    DEFAULT_BUDGET,
    FORMAT,
    INDEX_LIMIT,
    HTTPSource,
    TemporaryHTTPError,
    endpoint,
    parse_manifest,
)
from .sources import LocalSource, Source
from .storage import (
    atomic,
    canonical,
    check_node,
    clean_root,
    digest,
    disjoint,
    existing,
    flush_dir,
    object_path,
    read_json,
    require,
    store,
    stream,
    valid_id,
    writer,
)
from .tree import validate_tree


def init(source, vault):
    src = clean_root(source)
    root = clean_root(vault)
    check_node(src, directory=True)
    disjoint(src, root)
    require(not os.path.lexists(root), "choose a new vault directory")
    return initialize(root, dict(format=1, source=str(src)))


def init_http(url, vault, *, allow_http=False, max_bytes=DEFAULT_BUDGET):
    endpoint(url, allow_http)
    require(type(max_bytes) is int and max_bytes > 0, "invalid byte budget")
    return initialize(
        clean_root(vault),
        dict(
            format=2, kind="http", url=url, allow_http=allow_http, max_bytes=max_bytes
        ),
    )


def initialize(root, config):
    require(not os.path.lexists(root), "choose a new vault directory")
    root.mkdir(mode=0o700, parents=True)
    for folder in ("objects", "snapshots"):
        (root / folder).mkdir()
    atomic(root / "writer.lock", b"0")
    atomic(root / "config.json", canonical(config))
    atomic(root / "HEAD", canonical(dict(snapshot=None)))
    return {"status": "initialized"}


def open_vault(vault):
    root = clean_root(vault)
    for sub in ("objects", "snapshots"):
        check_node(root / sub, directory=True)
    cfg = read_json(root / "config.json")
    if cfg.get("format") == 2:
        require(
            set(cfg) == {"format", "kind", "url", "allow_http", "max_bytes"}
            and cfg["kind"] == "http"
            and type(cfg["allow_http"]) is bool
            and type(cfg["max_bytes"]) is int
            and cfg["max_bytes"] > 0,
            "bad remote configuration",
        )
        endpoint(cfg["url"], cfg["allow_http"])
        return root, cfg
    require(
        cfg.get("format") == 1
        and isinstance(cfg.get("source"), str)
        and Path(cfg["source"]).is_absolute(),
        "bad vault configuration",
    )
    return root, Path(cfg["source"])


def head(root):
    item = read_json(root / "HEAD")
    require(set(item) == {"snapshot"}, "invalid HEAD")
    return valid_id(item["snapshot"]) if item["snapshot"] is not None else None


def snapshot(root, key):
    rec = read_json(root / "snapshots" / (valid_id(key) + ".json"))
    require(
        digest(canonical(rec)) == key
        and set(rec) == {"files", "dirs", "parent", "created", "format"}
        and rec["format"] == 1,
        "invalid snapshot",
    )
    if rec["parent"] is not None:
        valid_id(rec["parent"])
    require(isinstance(rec["created"], str), "invalid timestamp")
    datetime.fromisoformat(rec["created"])
    validate_tree(rec)
    return rec


def select(root, key):
    current = head(root)
    require(current is not None, "no snapshots yet")
    if key is None:
        return current, snapshot(root, current)
    valid_id(key)
    while current:
        rec = snapshot(root, current)
        if key == current:
            return key, rec
        current = rec["parent"]
    raise ValueError("unpublished snapshot")


def manifest(source):
    files, dirs = LocalSource(clean_root(source)).index()
    document = dict(format=FORMAT, files=files, dirs=dirs)
    encoded = canonical(document)
    require(len(encoded) <= INDEX_LIMIT, "manifest exceeds 8 MiB")
    parse_manifest(encoded, sum(m["size"] for m in files.values()))
    return document


def changes(old, files, dirs):
    before = old["files"]
    return dict(
        added=sorted(files.keys() - before.keys()),
        modified=sorted(
            k for k in files.keys() & before.keys() if before[k] != files[k]
        ),
        removed=sorted(before.keys() - files.keys()),
        added_dirs=sorted(set(dirs) - set(old["dirs"])),
        removed_dirs=sorted(set(old["dirs"]) - set(dirs)),
    )


def sync(vault, *, dry_run=False, accept_removals=None, retries=0):
    require(type(retries) is int and 0 <= retries <= 3, "retries must be 0 through 3")
    root, src = open_vault(vault)
    if isinstance(src, dict):
        provider = HTTPSource(
            src["url"], allow_http=src["allow_http"], max_bytes=src["max_bytes"]
        )
    else:
        src = clean_root(src)
        disjoint(src, root)
        provider = LocalSource(src)
    attempt = 0
    while True:
        try:
            return capture(
                root, provider, dry_run=dry_run, accept_removals=accept_removals
            )
        except TemporaryHTTPError:
            if attempt >= retries:
                raise
            # capture has unwound the writer lock. Re-index on every attempt.
            time.sleep(2**attempt)
            attempt += 1


def capture(vault, provider: Source, *, dry_run=False, accept_removals=None):
    """Capture a trusted caller-supplied provider into an initialized vault."""
    root, _ = open_vault(vault)
    with writer(root):
        prev = head(root)
        old = snapshot(root, prev) if prev else dict(files={}, dirs=[])
        files, dirs = provider.index()
        validate_tree(dict(files=files, dirs=dirs))
        require(dirs == sorted(dirs), "directories must be sorted")
        delta = changes(old, files, dirs)
        token = digest(canonical(dict(parent=prev, files=files, dirs=dirs)))
        result = dict(
            snapshot=prev,
            files=len(files),
            logical_bytes=sum(m["size"] for m in files.values()),
            stored_bytes=0,
            changes=delta,
        )
        removed = delta["removed"] or delta["removed_dirs"]
        if removed:
            result["review"] = token
        if dry_run:
            return dict(result, status="preview")
        if accept_removals is not None:
            require(
                removed and accept_removals == token,
                "stale removal approval; preview again",
            )
        if removed and not accept_removals:
            return dict(result, status="blocked")
        seen = set()
        for name, meta in files.items():
            key = meta["sha256"]
            if key in seen:
                continue
            if store(root, provider, name, key, meta["size"]):
                result["stored_bytes"] += meta["size"]
            seen.add(key)
        provider.confirm()
        if prev and not any(delta.values()):
            return dict(result, status="unchanged")
        rec = dict(
            format=1,
            files=files,
            dirs=dirs,
            parent=prev,
            created=datetime.now(UTC).isoformat(),
        )
        data = canonical(rec)
        key = digest(data)
        path = root / "snapshots" / (key + ".json")
        require(not os.path.lexists(path), "snapshot already exists")
        atomic(path, data)
        require(
            snapshot(root, key) == rec and head(root) == prev, "publication conflict"
        )
        atomic(root / "HEAD", canonical(dict(snapshot=key)))
        return dict(result, snapshot=key, status="published")


def history(vault, *, verify=False, latest=False):
    root, _ = open_vault(vault)
    key = head(root)
    results = []
    checked = set()
    while key:
        rec = snapshot(root, key)
        files = rec["files"]
        if verify:
            for meta in files.values():
                pair = (meta["sha256"], meta["size"])
                if pair not in checked:
                    existing(root, *pair)
                    checked.add(pair)
        results.append(
            dict(
                snapshot=key,
                created=rec["created"],
                files=len(files),
                logical_bytes=sum(m["size"] for m in files.values()),
            )
        )
        if latest:
            break
        key = rec["parent"]
    if verify:
        require(results, "no snapshots yet")
    return dict(
        status="verified" if verify else ("ready" if results else "empty"),
        snapshots=results,
        objects_checked=len(checked),
    )


def restore(vault, destination, *, key=None):
    root, src = open_vault(vault)
    dest = clean_root(destination)
    disjoint(dest, root)
    if isinstance(src, Path):
        disjoint(dest, src)
    require(not os.path.lexists(dest), "restore requires a new destination")
    selected, rec = select(root, key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".huoshui-") as scratch:
        output = Path(scratch) / "tree"
        output.mkdir()
        for name in rec["dirs"]:
            (output / name).mkdir()
        for name, meta in rec["files"].items():
            pair = meta["sha256"], meta["size"]
            with (output / name).open("xb") as f:
                require(
                    stream(object_path(root, pair[0]), f) == pair, "corrupt stored file"
                )
                f.flush()
                os.fsync(f.fileno())
        require(
            LocalSource(output).index() == (rec["files"], rec["dirs"]),
            "restore read-back failed",
        )
        require(not os.path.lexists(dest), "destination appeared during restore")
        os.rename(output, dest)
        flush_dir(dest.parent)
    return dict(status="restored", snapshot=selected, files=len(rec["files"]))
