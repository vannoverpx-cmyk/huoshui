"""Snapshot protocol: publish immutable data first, replace HEAD last."""

import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .storage import (
    atomic,
    canonical,
    check_node,
    clean_root,
    component,
    digest,
    disjoint,
    existing,
    flush_dir,
    object_path,
    read_json,
    require,
    scan,
    store,
    stream,
    valid_id,
    writer,
)


def init(source, vault):
    src = clean_root(source)
    root = clean_root(vault)
    check_node(src, directory=True)
    disjoint(src, root)
    require(not os.path.lexists(root), "choose a new vault directory")
    root.mkdir(mode=0o700, parents=True)
    for folder in ("objects", "snapshots"):
        (root / folder).mkdir()
    atomic(root / "writer.lock", b"0")
    atomic(root / "config.json", canonical(dict(format=1, source=str(src))))
    atomic(root / "HEAD", canonical(dict(snapshot=None)))
    return {"status": "initialized"}


def open_vault(vault):
    root = clean_root(vault)
    for sub in ("objects", "snapshots"):
        check_node(root / sub, directory=True)
    cfg = read_json(root / "config.json")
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


def validate_tree(record):
    dirs = record["dirs"]
    files = record["files"]
    require(isinstance(dirs, list) and isinstance(files, dict), "malformed tree")
    paths = set()
    parents = {""}
    for path in [*dirs, *files]:
        require(isinstance(path, str), "invalid path")
        normalized = "/".join(component(part) for part in path.split("/"))
        require(
            normalized not in paths and path.rpartition("/")[0] in parents,
            "duplicate or missing parent",
        )
        paths.add(normalized)
        if path not in files:
            parents.add(path)
    for meta in files.values():
        require(
            isinstance(meta, dict)
            and set(meta) == {"sha256", "size"}
            and type(meta["size"]) is int
            and meta["size"] >= 0,
            "invalid object metadata",
        )
        valid_id(meta["sha256"])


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


def inventory(root):
    sigs, dirs = scan(root)
    files = {}
    for name, sig in sigs.items():
        key, size = stream(root / name, expected=sig)
        files[name] = dict(sha256=key, size=size)
    require((sigs, dirs) == scan(root), "source changed during scan")
    return files, dirs, sigs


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


def sync(vault, *, dry_run=False, accept_removals=None):
    root, src = open_vault(vault)
    src = clean_root(src)
    disjoint(src, root)
    with writer(root):
        prev = head(root)
        old = snapshot(root, prev) if prev else dict(files={}, dirs=[])
        files, dirs, sigs = inventory(src)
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
            if store(root, src / name, sigs[name], key, meta["size"]):
                result["stored_bytes"] += meta["size"]
            seen.add(key)
        require(scan(src) == (sigs, dirs), "source changed before publication")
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
            inventory(output)[:2] == (rec["files"], rec["dirs"]),
            "restore read-back failed",
        )
        require(not os.path.lexists(dest), "destination appeared during restore")
        os.rename(output, dest)
        flush_dir(dest.parent)
    return dict(status="restored", snapshot=selected, files=len(rec["files"]))
