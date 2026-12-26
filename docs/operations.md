# Operating HuoShui

## Upgrading from 0.1

Local vaults keep their original configuration and snapshot format. Verify and back up the vault before upgrading. Use a separate new vault for each remote source. Remote vault configuration requires 0.2 or later. See [HTTP(S) sources](providers.md) for the wire format and limits. Both verify and restore read locally.

## Unattended capture

Start with a copy of a quiet, non-sensitive folder. Initialize once. For a scheduled job, select the Python executable in your virtual environment and pass these arguments, using the full path to the vault.

```text
-m huoshui sync /absolute/path/to/vault --json
```

Use a standard user account and one scheduler per vault. Choose a period when writers are stopped. In Windows Task Scheduler, quote paths containing spaces. In cron, use absolute paths for both the interpreter and the vault. Save logs outside the source and vault, in a private directory. Never pass a review value to an automatic job. The program exits after one scan.

| Exit | Response |
|---|---|
| 0 | Inspect the status for published, unchanged or preview. |
| 1 | Check free space, mounts, permissions and concurrent writers. Run verify before continuing. |
| 2 | Check command syntax. |
| 3 | Inspect the full JSON diff and confirm the source is complete. Review values are tied to an exact tree. |
| 130 | The job was interrupted. Inspect history before rerunning. |

### Recovery drill

1. Run `huoshui verify VAULT`. It reads the complete published chain and each distinct referenced object.
2. Choose an ID from `huoshui history VAULT`.
3. Run `huoshui restore VAULT NEW_DIRECTORY --snapshot FULL_ID` outside both the vault and the original tree. Run in the original OS environment with the same path conventions. The source may be offline.
4. Open representative restored data in your own application. Byte equality cannot establish domain correctness.
5. For disaster recovery keep a separate, regularly tested copy of the entire vault, taken while idle.

A failed write can leave a staging file, an unreferenced object or an unpublished manifest. Do not infer publication from filenames. Consult HEAD through the CLI. If a sync fails near HEAD replacement, inspect status and verify, then rerun with a stable source. Reused data is checked before publication. If verification fails, preserve the vault for investigation and use a known good backup. There is no automatic repair or garbage collection.

### Storage budget

Allow space for every distinct file revision, full snapshot manifests, the largest new file and a complete restore. The vault grows even if you remove files from the source. Files are streamed in blocks of at most 1 MiB. Remote manifests are held in memory. Metadata scales with path count. Small edits to a large archive require a new copy of the entire archive.

## 定时与故障处理

在任务计划程序或 cron 中指定虚拟环境 Python 的完整路径，使用上面的参数并替换存储库绝对路径。避开数据写入时间，每个存储库只安排一个写入者。日志单独保存，不放入来源或存储库。返回码 3 时人工检查来源和差异，不要让脚本自动确认。

中断后先查看历史并运行全量校验，再决定是否重试。未引用的文件可能是中断留下的，请勿按文件名手工修改版本指针。校验失败时保留现场，从独立备份恢复到新目录，实际打开文件检查。存储按完整文件去重，大压缩包改动一个字节也会产生一个完整的新对象。
