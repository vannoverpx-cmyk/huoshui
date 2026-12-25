"""Human and JSON interfaces. No credentials, remote calls or system scheduler."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core
from .storage import VaultError, clean_root, require


def demo(folder):
    base = clean_root(folder)
    require(not base.exists(), "choose a new demo directory")
    source = base / "incoming"
    vault = base / "vault"
    source.mkdir(parents=True)
    data = source / "gauges.csv"
    data.write_bytes(b"station,mm\nA,12\n")
    (source / "notes.txt").write_bytes(b"Generated for the HuoShui demo.\n")
    core.init(source, vault)
    first = core.sync(vault)
    data.write_bytes(b"station,mm\nA,17\n")
    second = core.sync(vault)
    check = core.history(vault, verify=True)
    core.restore(vault, base / "restored", key=first["snapshot"])
    return dict(
        status="demo complete",
        first=first["snapshot"],
        second=second["snapshot"],
        stored_bytes=second["stored_bytes"],
        objects_checked=check["objects_checked"],
        result="Compare incoming/gauges.csv (17) and restored/gauges.csv (12).",
    )


def parser():
    top = argparse.ArgumentParser(
        prog="huoshui", description="Verified local dataset snapshots."
    )
    top.add_argument("--version", action="version", version=f"huoshui {__version__}")
    sub = top.add_subparsers(dest="command", required=True)
    for name, help_text, args in [
        ("demo", "run a synthetic two-version example", "folder"),
        ("init", "bind a folder to a new vault", "source vault"),
        ("sync", "publish a changed dataset", "vault"),
        ("status", "show the current snapshot", "vault"),
        ("history", "list published snapshots, newest first", "vault"),
        ("verify", "read and verify the entire published history", "vault"),
        ("restore", "recover into a new directory", "vault destination"),
    ]:
        p = sub.add_parser(name, help=help_text)
        for arg in args.split():
            p.add_argument(arg, type=Path)
        p.add_argument("--json", action="store_true", help="emit one JSON object")
        if name == "sync":
            group = p.add_mutually_exclusive_group()
            group.add_argument(
                "--dry-run",
                action="store_true",
                help="preview changes without publishing",
            )
            group.add_argument(
                "--accept-removals",
                metavar="REVIEW",
                help="approve the exact reviewed tree",
            )
        if name == "restore":
            p.add_argument(
                "--snapshot", metavar="ID", help="full snapshot ID (default: latest)"
            )
    return top


def dispatch(a):
    if a.command == "demo":
        return demo(a.folder)
    if a.command == "init":
        return core.init(a.source, a.vault)
    if a.command == "sync":
        return core.sync(a.vault, dry_run=a.dry_run, accept_removals=a.accept_removals)
    if a.command == "restore":
        return core.restore(a.vault, a.destination, key=a.snapshot)
    return core.history(
        a.vault, verify=a.command == "verify", latest=a.command == "status"
    )


def display(result):
    lines = [f"HuoShui  |  {result['status']}"]
    for key, value in result.items():
        if key == "snapshots":
            lines.extend(
                f"{r['created']}  {r['files']} files  {r['snapshot']}" for r in value
            )
        elif key == "changes":
            for kind, names in value.items():
                if names:
                    lines.append(f"{kind} ({len(names)})")
                    lines.extend(
                        "  " + json.dumps(n, ensure_ascii=False) for n in names[:20]
                    )
                    if len(names) > 20:
                        lines.append("  ... use --json to see all paths")
        elif key != "status":
            lines.append(f"{key}: {value}")
    if result.get("review") and result["status"] in ("blocked", "preview"):
        lines.append(
            "Review all paths with sync VAULT --dry-run --json before using --accept-removals REVIEW."
        )
    return "\n".join(lines)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = dispatch(args)
    except (
        VaultError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        error = (
            str(exc)
            if isinstance(exc, VaultError)
            else f"{type(exc).__name__}: check paths, permissions, storage and record integrity"
        )
        result = dict(status="error", error=error)
    except KeyboardInterrupt:
        result = dict(status="interrupted")
    text = json.dumps(result, sort_keys=True) if args.json else display(result)
    out = sys.stdout if args.json or result["status"] != "error" else sys.stderr
    if hasattr(out, "reconfigure"):
        out.reconfigure(errors="backslashreplace")
    print(text, file=out)
    return {"blocked": 3, "error": 1, "interrupted": 130}.get(result["status"], 0)
