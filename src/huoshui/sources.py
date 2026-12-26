"""Read-only providers. A provider can stream bytes, but never publishes a head."""

from pathlib import Path
from typing import BinaryIO, Protocol

from .storage import require, scan, stream


class Source(Protocol):
    """One instance per capture. Names are portable POSIX paths relative to the source."""

    def index(self) -> tuple[dict[str, dict], list[str]]:
        """Return file metadata (sha256 and size) and sorted directories, parents first."""
        ...

    def copy_to(self, name: str, output: BinaryIO) -> None:
        """Write exactly one object from the indexed generation."""
        ...

    def confirm(self) -> None:
        """Raise VaultError if the source generation changed during capture."""
        ...


class LocalSource:
    def __init__(self, root: Path):
        self.root = root

    def index(self):
        self.sigs, self.dirs = scan(self.root)
        files = {}
        for name, sig in self.sigs.items():
            key, size = stream(self.root / name, expected=sig)
            files[name] = dict(sha256=key, size=size)
        self.confirm()
        return files, self.dirs

    def copy_to(self, name, output):
        stream(self.root / name, output, self.sigs[name])

    def confirm(self):
        require(scan(self.root) == (self.sigs, self.dirs), "source changed; retry")
