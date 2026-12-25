# HuoShui · 活水

**Keep a recoverable history of a changing folder.** [简体中文](README.zh-CN.md) · [Safety](SECURITY.md) · [Vault format](docs/format.md) · [Roadmap](ROADMAP.md)

A lab revises a measurement from 12 to 17. The file is the same length. Its timestamp may even be unchanged. HuoShui reads the bytes, saves the revision, and lets you recover yesterday’s reading into a separate folder.

![Two snapshots share the same unchanged notes object](docs/flow.svg)

**0.1.0** · Local directories · Python 3.12+ · Standard library at runtime · No network, credentials or telemetry

## Try it in one minute

Download `huoshui-0.1.0.pyz` from **Releases**. In a directory where `water-demo` does not exist, run

```sh
python huoshui-0.1.0.pyz demo water-demo
python huoshui-0.1.0.pyz verify water-demo/vault
```

Open `water-demo/incoming/gauges.csv` and `water-demo/restored/gauges.csv`. You should see **17** and **12**. Two versions of two files occupy three content objects. The example only creates synthetic data. On Windows, substitute `py -3.13` for `python` if necessary.

## Put your own folder under version control

Install the wheel from Releases in an active virtual environment, or run `python -m pip install .` from a source checkout. The example assumes an existing folder named `readings`. Use separate paths and choose a **new** vault and restore directory.

```sh
python -m pip install --no-deps ./huoshui_snapshots-0.1.0-py3-none-any.whl
huoshui init readings readings-vault
huoshui sync readings-vault --dry-run --json
huoshui sync readings-vault
huoshui status readings-vault
huoshui history readings-vault
huoshui verify readings-vault
huoshui restore readings-vault recovered
```

For a specific version, append `--snapshot FULL_ID` to the restore command. IDs are the full 64-character values from `history`. All subcommands accept `--json`. You can also use `python -m huoshui` or the downloaded zipapp for every command.

### When a file disappears

A sync that would omit a file **or directory** stops with exit code **3**. Inspect the complete change list with `huoshui sync readings-vault --dry-run --json`. If the removal is intentional, use the returned `review` value:

```sh
huoshui sync readings-vault --accept-removals REVIEW
```

Replace `REVIEW` with that exact value. It covers the previous snapshot and the proposed names and content. A changed tree invalidates the approval. Earlier snapshots remain recoverable. Never approve removals in a scheduled job automatically.

## Operating model

| Property | Behavior in 0.1 |
|---|---|
| Incremental storage | One object per distinct file content. Every sync reads the source and verifies reused objects. Budget for full reads. |
| Publication | Objects and manifests are staged first. A single atomic HEAD replacement publishes a snapshot. |
| Concurrency | One cooperative writer per local vault. Readers follow committed history. |
| Recovery | Restore into a new path, verify all output bytes, then publish the directory. |
| Missing source | Return an error. A missing directory cannot silently become an empty snapshot. |
| Exit codes | 0 success or preview, 1 operational failure, 2 argument error, 3 removal blocked, 130 interrupted. |
| Disk use | All history is retained. No prune or automatic deletion in this release. |

**Keep a separate backup.** This version assumes a trusted local filesystem, stable data during capture and a private vault. It does not encrypt data, preserve file permissions or take consistent snapshots of a live database. See [operations](docs/operations.md) for scheduling, privacy and failure recovery.

## Build and contribute

[Contributing](CONTRIBUTING.md) · [Example](examples/weather.py) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE)

The project is independent of any cloud provider. The first release has no cloud integrations. Please use synthetic reproductions and keep vaults and personal logs out of issues.
