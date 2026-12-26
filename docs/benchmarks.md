# Transfer benchmark · 增量传输实测

HuoShui 0.2.0 · Windows · Python 3.13 · one run per stage · synthetic inputs only

A loopback HTTP server generates 1,024 distinct 10 MiB objects. Each consists of one four-byte integer repeated throughout. Generation is deterministic. One file changes without changing its length. The final sync repeats that dataset.

| Stage / 阶段 | File GETs | File body bytes | Manifest body bytes | Wall time |
| --- | ---: | ---: | ---: | ---: |
| First / 首次 | 1,024 | 10,737,418,240 | 223,164 | 65.523 s |
| One change / 修改一件 | 1 | 10,485,760 | 223,164 | 14.522 s |
| Repeat / 再次同步 | 0 | 0 | 223,164 | 14.822 s |

The server counts file and manifest response bodies separately. The test checks stored object bytes against those counters, then verifies history. Timings include local verification, exclude setup and final history audit, and depend on CPU, storage, and filesystem. No TLS, internet latency, headers or protocol overhead are measured. This is file-level reuse. Changing one byte may require fetching the whole file.

1,024 个合成文件，每件 10 MiB。第二轮仅修改一个等长文件，正文比全量少传约 99.90%。每轮还要读取两次清单、核验本地内容。这里的秒数仅为一次回环测试，不能推算公网速度。按整文件复用，即使只改一个字节，也可能重新下载整件。

## Reproduce · 复现

From the checkout root with the 0.2.0 wheel installed, run the small smoke test first. The large case uses a temporary local vault. Allow at least 12 GiB free on the temporary volume. Use a local temporary directory outside synced folders. All tests generate their own inputs and clean up their temporary vaults on normal exit.

安装 0.2.0 后在仓库根目录运行。大规模实验请在临时目录所在卷预留至少 12 GiB，先执行小样。无需外部网络。

~~~sh
python tools/benchmark.py
python tools/benchmark.py --large
python tools/history_bench.py
~~~

## History and catalog · 历史与目录

- 52 simulated revisions, each with a stable 1 MiB object and a changing 4 KiB file. All snapshots verified and revision one restored. Stored object bodies totaled 1,261,568 bytes, excluding metadata and filesystem allocation.
- 100,000 names in an in-memory provider referenced one identical two-byte value. Capture took 2.266 s in this run. This tests catalog handling, not physical small-file throughput or HTTP manifest capacity.

连续 52 次模拟修订后验证全部历史，成功恢复第一版。对象正文合计 1,261,568 字节，不含元数据和文件系统开销。10 万条目录记录共用同一份两字节内容，仅测试自定义内存数据源的目录处理，不能代表 10 万个独立文件的磁盘读写或 HTTP 下载性能。

## Replay · 演示说明

[The replay](../site/demo.gif) uses the released Python zipapp. It captures real command output for two synthetic rainfall records (12 then 17 mm), a no-change sync, verification and restoring the initial snapshot. Timing is edited, IDs shortened and commands displayed using portable paths. The last two lines show the CSV values read back from disk. The offline demo in the README reproduces the same edit and recovery.

演示是正式程序输出的脱敏回放。调整了播放时间，缩写了快照标识符，最后展示真实恢复文件与当前文件的读数。
