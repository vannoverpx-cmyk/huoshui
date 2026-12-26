# A real public feed · 公开数据示例

Use the released 0.2.0 wheel in an isolated environment. From the current repository checkout, run

~~~sh
python examples/earthquakes.py --fetch
~~~

This contacts the [USGS GeoJSON feed](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) once for the past day, with the standard Python URL opener and system proxy settings. It validates the collection, snapshots the local file twice, verifies the vault and compares the restored bytes with the download. The temporary directory is cleaned up on exit. The script prints only aggregate counts, a digest and test results.

The second sync reuses local content. The example does not claim remote incremental support for arbitrary JSON. No USGS data is bundled. This is a maintainer demonstration, with no implied endorsement or adoption by USGS. See [source credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits). Counts change continuously. This example is for software testing only.

示例使用标准库下载一次 USGS 过去一天的公开地震数据，再在临时目录演示本地快照、复用和恢复。不发布数据，不代表 USGS 采用或推荐本项目。运行时数据会变化。本例仅作软件测试。

## Unattended retries · 开发版有限重试

Available in the development checkout only, starting at 0.3.0.dev0. Install from source in a separate environment. Supply an existing HTTP(S) vault.

~~~sh
huoshui sync example-vault --retries 2 --json
~~~

The default is zero. You can request up to three extra attempts after HTTP 502, 503 or 504 without Retry-After. Waits are 1, 2 and 4 seconds. Each attempt releases the writer lock before waiting and starts with a fresh index. This can transfer more bytes. Never automatically approve removals. Exit 3 needs review. Exit 1 requires diagnosis. Exit 130 means interruption. JSON can include paths, so keep it private. No scheduler is installed.

仅开发版支持。默认不重试。只对未给出 Retry-After 的 502、503、504 最多额外重试三次。限流、证书、完整性及移除审核问题均不自动放行。每次重新读取清单，可能增加流量。JSON 可能包含路径，请勿公开。
