# Roadmap · 路线图

Released [0.1 and 0.2](CHANGELOG.md) support local snapshots, a read-only source protocol and HTTP(S) manifests. Current development priorities follow observed connection failures and the need to protect historical snapshots.

| Stage | Work | Acceptance |
|---|---|---|
| 0.3 | Bounded retry and noninteractive runs | Transient errors can recover. Permanent errors, removal review and cancellation stop safely. Preserve the last published snapshot. |
| 0.4 | Retention planning | Prove ownership and reachability in a read-only plan, including interrupted runs. |
| 0.5 | Optional provider adapters | Keep credentials out of repositories, commands and reports. |
| Later | Scheduling helpers and accessible desktop controls | Explain scope, offline diagnosis and cancellation. |

These are proposals. No scheduler, automatic pruning or authenticated cloud adapter ships in 0.2. Requests and failure reports are welcome in [Discussions](https://github.com/vannoverpx-cmyk/huoshui/discussions).
