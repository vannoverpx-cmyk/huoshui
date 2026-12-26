"""Human and JSON interfaces. No credentials, remote calls or system scheduler."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core
from .storage import VaultError, clean_root, component, require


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
        prog="huoshui", description="Verified local and HTTP(S) dataset snapshots."
    )
    top.add_argument("--version", action="version", version=f"huoshui {__version__}")
    sub = top.add_subparsers(dest="command", required=True)
    for name, help_text, args in [
        ("demo", "run a synthetic two-version example", "folder"),
        ("init", "bind a folder to a new vault", "source vault"),
        ("init-http", "bind a trusted manifest URL to a new vault", "url vault"),
        ("manifest", "print a shareable manifest of a public folder", "source"),
        ("sync", "publish a changed dataset", "vault"),
        ("status", "show the current snapshot", "vault"),
        ("history", "list published snapshots, newest first", "vault"),
        ("verify", "read and verify the entire published history", "vault"),
        ("restore", "recover into a new directory", "vault destination"),
    ]:
        p = sub.add_parser(name, help=help_text)
        for arg in args.split():
            p.add_argument(arg, type=str if arg == "url" else Path)
        if name == "manifest":
            p.add_argument(
                "--output", type=Path, help="create a new UTF-8 file outside the source"
            )
        if name == "init-http":
            p.add_argument(
                "--allow-http",
                action="store_true",
                help="allow cleartext HTTP for a trusted test server",
            )
            p.add_argument(
                "--max-bytes",
                type=int,
                default=core.DEFAULT_BUDGET,
                help="maximum logical dataset bytes (default 10 GiB)",
            )
        p.add_argument("--json", action="store_true", help="emit one JSON object")
        if name == "sync":
            p.add_argument(
                "--retries",
                type=int,
                choices=range(4),
                default=0,
                help="extra attempts after HTTP 502/503/504 without Retry-After",
            )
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
    if a.command == "init-http":
        return core.init_http(
            a.url, a.vault, allow_http=a.allow_http, max_bytes=a.max_bytes
        )
    if a.command == "manifest":
        return core.manifest(a.source)
    if a.command == "sync":
        return core.sync(
            a.vault,
            dry_run=a.dry_run,
            accept_removals=a.accept_removals,
            retries=a.retries,
        )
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
        if args.command == "manifest":
            data = core.canonical(result)
            if args.output is None:
                if hasattr(sys.stdout, "buffer"):
                    sys.stdout.buffer.write(data)
                else:
                    print(data.decode().rstrip())
            else:
                parent = clean_root(args.output.parent)
                component(args.output.name)
                dest = parent / args.output.name
                require(
                    not dest.is_relative_to(clean_root(args.source)),
                    "write the manifest outside the source",
                )
                with dest.open("xb") as out:
                    out.write(data)
                print(json.dumps({"status": "exported", "files": len(result["files"])}))
            return 0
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
