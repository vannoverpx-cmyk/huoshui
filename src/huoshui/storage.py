"""Vault primitives. A vault has one writer and immutable content objects."""

import hashlib
import json
import os
import re
import stat
import tempfile
import unicodedata
from contextlib import contextmanager
from pathlib import Path

BLOCK = 1024 * 1024
ID = re.compile("[0-9a-f]{64}")
DEVICE = re.compile(r"(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.I)


class VaultError(Exception):
    """A failed precondition; safe to report without printing host paths."""


def require(condition, message):
    if not condition:
        raise VaultError(message)


def canonical(value):
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_id(value):
    require(
        isinstance(value, str) and ID.fullmatch(value),
        "expected a full lowercase snapshot or object ID",
    )
    return value


def component(name):
    require(
        isinstance(name, str)
        and name
        and not name.endswith((" ", "."))
        and not any(
            c in '<>:"/\\|?*' or unicodedata.category(c) in {"Cc", "Cs"} for c in name
        )
        and not DEVICE.fullmatch(name.split(".", 1)[0].rstrip()),
        "unsafe or non-portable name",
    )
    return unicodedata.normalize("NFC", name).casefold()


def check_node(path, *, directory=False):
    info = path.lstat()
    require(
        not getattr(info, "st_file_attributes", 0) & 0x400
        and (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode),
        "expected plain directories and regular files; links and special files are refused",
    )
    return info


def clean_root(value):
    path = Path(value).expanduser().absolute()
    require(".." not in path.parts, "use a path without '..'")
    # Inspect existing ancestors before resolving, including junctions on Windows.
    for parent in reversed([path, *path.parents]):
        if os.path.lexists(parent):
            check_node(parent, directory=True)
    return path.resolve()


def disjoint(a, b):
    require(
        not (a.is_relative_to(b) or b.is_relative_to(a)),
        "source, vault and restore paths must be separate",
    )


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def scan(root):
    """Return file identities and all subdirectories, including empty ones."""
    check_node(root, directory=True)
    files = {}
    dirs = []
    pending = [root]
    while pending:
        folder = pending.pop()
        seen = set()
        check_node(folder, directory=True)
        for path in sorted(folder.iterdir()):
            key = component(path.name)
            require(key not in seen, "case or Unicode name collision")
            seen.add(key)
            rel = path.relative_to(root).as_posix()
            if stat.S_ISDIR(path.lstat().st_mode):
                check_node(path, directory=True)
                dirs.append(rel)
                pending.append(path)
            else:
                files[rel] = signature(check_node(path))
    return files, sorted(dirs)


def stream(path, output=None, expected=None):
    info = check_node(path)
    before = signature(info)
    require(expected is None or before == expected, "source changed; retry")
    h = hashlib.sha256()
    count = 0
    with path.open("rb") as src:
        # Windows can report birth time via stat and change time via fstat.
        opened = signature(os.fstat(src.fileno()))
        require(opened[:4] == before[:4], "file replaced while opening")
        while data := src.read(BLOCK):
            h.update(data)
            count += len(data)
            if output is not None:
                output.write(data)
        require(
            signature(os.fstat(src.fileno())) == opened, "file changed while reading"
        )
    require(
        signature(check_node(path)) == before and count == info.st_size,
        "file changed during scan",
    )
    return h.hexdigest(), count


def flush_dir(path):
    if os.name == "posix":
        handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)


@contextmanager
def staged(folder):
    check_node(folder, directory=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, prefix=".pending-") as f:
        tmp = Path(f.name)
    try:
        yield tmp
    finally:
        tmp.unlink(missing_ok=True)


def atomic(path, data):
    with staged(path.parent) as tmp:
        with tmp.open("wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        require(not os.path.lexists(path) or check_node(path), "invalid destination")
        os.replace(tmp, path)
        flush_dir(path.parent)


@contextmanager
def writer(root):
    lock = root / "writer.lock"
    check_node(lock)
    with lock.open("r+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise VaultError("vault busy or locking unsupported") from exc
        yield


def read_json(path):
    check_node(path)
    data = path.read_bytes()
    result = json.loads(data)
    require(isinstance(result, dict) and canonical(result) == data, "invalid record")
    return result


def object_path(root, key):
    return root / "objects" / valid_id(key)


def existing(root, key, size):
    require(
        stream(object_path(root, key)) == (key, size),
        "stored object failed verification",
    )


def store(root, path, sig, key, size):
    target = object_path(root, key)
    if os.path.lexists(target):
        existing(root, key, size)
        return False
    with staged(target.parent) as tmp:
        with tmp.open("wb") as out:
            require(
                stream(path, out, sig) == (key, size), "source changed while copying"
            )
            out.flush()
            os.fsync(out.fileno())
        require(stream(tmp) == (key, size), "staged bytes failed verification")
        require(not os.path.lexists(target), "object appeared during sync")
        os.replace(tmp, target)
        flush_dir(target.parent)
    return True
