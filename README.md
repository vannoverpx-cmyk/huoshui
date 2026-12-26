# HuoShui · 活水

[Website](https://vannoverpx-cmyk.github.io/huoshui/) · [简体中文](README.zh-CN.md) · [Download v0.2.0](https://github.com/vannoverpx-cmyk/huoshui/releases/tag/v0.2.0) · [Safety](SECURITY.md) · [Vault format](docs/format.md) · [Roadmap](ROADMAP.md)

![HuoShui · Keep your datasets flowing](site/cover.png)

**Update the data. Keep the history.** Capture local folders or HTTP(S) datasets with a manifest. Reuse verified files, check SHA-256 and restore an earlier snapshot offline into a separate directory.

Python 3.12+ · Windows / Linux / macOS · Standard library at runtime · Apache 2.0 · No telemetry

[Maintainers](MAINTAINERS.md) · [Discussions](https://github.com/vannoverpx-cmyk/huoshui/discussions) · [Public feed tutorial and development retry guide](docs/field-guide.md)

Stable downloads are 0.2.0. The main branch tracks 0.3.0.dev0.

## A 10 GiB dataset with a 10 MiB change

In our loopback HTTP test, revising one of 1,024 files transferred only its 10 MiB body. Repeating the sync fetched zero file bodies. Each run also read 223,164 manifest bytes and verified local objects. [Results and reproducible benchmarks](docs/benchmarks.md)

## A revision with the same file size

A rainfall reading changes from 12 to 17 mm. HuoShui detects the edit, reuses the notes and restores the first reading. [Play with controls](https://vannoverpx-cmyk.github.io/huoshui/#demo) · [Static frame](site/poster.png)

![Released CLI output replay with shortened IDs and edited timing](site/demo.gif)

## Try it in one minute

Download `huoshui-0.2.0.pyz` from **Releases**. In a directory where `water-demo` does not exist, run

```sh
python huoshui-0.2.0.pyz demo water-demo
python huoshui-0.2.0.pyz verify water-demo/vault
```

Open `water-demo/incoming/gauges.csv` and `water-demo/restored/gauges.csv`. You should see **17** and **12**. Two versions of two files occupy three content objects. The example only creates synthetic data. On Windows, substitute `py -3.13` for `python` if necessary.

## Try a remote dataset

These commands contact GitHub for two synthetic rainfall files. No account is needed. The URL points to a **manifest**, not an arbitrary web page.

~~~sh
python huoshui-0.2.0.pyz init-http https://raw.githubusercontent.com/vannoverpx-cmyk/huoshui/v0.2.0/examples/rain/manifest.json rain-vault
python huoshui-0.2.0.pyz sync rain-vault --dry-run --json
python huoshui-0.2.0.pyz sync rain-vault
python huoshui-0.2.0.pyz verify rain-vault
python huoshui-0.2.0.pyz restore rain-vault rain-copy
~~~

Run sync again to reuse both objects without requesting their payloads. The manifest is rechecked before publication. If a body is incomplete, a digest differs or the source changes mid-transfer, the previous snapshot stays current. Restore works offline.

[Publish your own manifest, run a local HTTP demo or implement a Python source](docs/providers.md). HTTPS is the default. Only enable cleartext for trusted test networks. Use public, secret-free URLs. Local 0.1 vaults continue to work without migration.

## Put your own folder under version control

Install the wheel from Releases in an active virtual environment, or run `python -m pip install .` from a source checkout. The example assumes an existing folder named `readings`. Use separate paths and choose a **new** vault and restore directory.

```sh
python -m pip install --no-deps ./huoshui_snapshots-0.2.0-py3-none-any.whl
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

| Property | Behavior in 0.2 |
|---|---|
| Incremental storage | One object per distinct file content. Local scans read every file. Remote sync only fetches missing content. Reused objects are verified. |
| Publication | Objects and manifests are staged first. A single atomic HEAD replacement publishes a snapshot. |
| Concurrency | One cooperative writer per local vault. Readers follow committed history. |
| Recovery | Restore into a new path, verify all output bytes, then publish the directory. |
| Missing source | Return an error. A missing directory cannot silently become an empty snapshot. |
| Exit codes | 0 success or preview, 1 operational failure, 2 argument error, 3 removal blocked, 130 interrupted. |
| Disk use | All history is retained. No prune or automatic deletion in this release. |

**Keep a separate backup.** This version assumes a trusted local filesystem, stable data during capture and a private vault. It does not encrypt data, preserve file permissions or take consistent snapshots of a live database. See [operations](docs/operations.md) for scheduling, privacy and failure recovery.

## Build and contribute

[Contributing](CONTRIBUTING.md) · [Example](examples/weather.py) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE)

The project is independent of any cloud provider. The HTTP provider uses static manifests. There are no proprietary cloud adapters. Please use synthetic reproductions and keep vaults and personal logs out of issues.
