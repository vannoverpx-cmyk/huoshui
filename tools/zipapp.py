"""Pack a reproducible, source-only application with an explicit member list."""

import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    with zipfile.ZipFile(sys.argv[1], "x", compression=zipfile.ZIP_DEFLATED) as archive:

        def add(name, data):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)

        add("__main__.py", b"from huoshui.cli import main\nraise SystemExit(main())\n")
        add("LICENSE", (root / "LICENSE").read_bytes())
        for name in (
            "__init__",
            "__main__",
            "cli",
            "core",
            "storage",
            "remote",
            "sources",
            "tree",
        ):
            member = f"huoshui/{name}.py"
            add(member, (root / "src" / member).read_bytes())
