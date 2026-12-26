# 活水 · HuoShui

[中文官网](https://vannoverpx-cmyk.github.io/huoshui/zh.html) · [English](README.md) · [下载 v0.2.0](https://github.com/vannoverpx-cmyk/huoshui/releases/tag/v0.2.0) · [安全边界](SECURITY.md) · [路线图](ROADMAP.md)

![活水 · 数据集快照](site/cover.png)

**数据持续更新，历史随时可回。** 为本地目录和支持清单的 HTTP(S) 数据集保存快照。复用已校验的文件，逐件核对 SHA-256，离线恢复到独立目录。

Python 3.12+ · Windows / Linux / macOS · 运行时仅需标准库 · Apache 2.0 · 无遥测

[维护说明](MAINTAINERS.md) · [讨论区](https://github.com/vannoverpx-cmyk/huoshui/discussions) · [公开数据示例与重试指南](docs/field-guide.md)

正式版仍为 0.2.0，主分支为 0.3.0.dev0 开发版。

## 10 GiB 的数据，只修改了 10 MiB

本机 HTTP 实验中，1,024 个文件只改一件，第二轮只传这件的 10 MiB 正文。第三轮无变化，正文传输为零。每轮另读 223,164 字节清单，仍需本地校验。[查看实测与复现脚本](docs/benchmarks.md)

## 一次等长修订

雨量从 12 毫米修订为 17 毫米。活水识别内容变化、复用说明文件，并恢复第一版。[播放可停止的演示](https://vannoverpx-cmyk.github.io/huoshui/zh.html#demo) · [静态图](site/poster.png)

![正式版终端输出回放，时间经调整，标识符已缩短](site/demo.gif)

## 一分钟体验

在 GitHub 仓库的 Releases 下载 `huoshui-0.2.0.pyz`。选择一个还没有 `water-demo` 目录的位置运行以下命令。Windows 也可把 `python` 替换成 `py -3.13`。

```sh
python huoshui-0.2.0.pyz demo water-demo
python huoshui-0.2.0.pyz verify water-demo/vault
```

打开 `water-demo/incoming/gauges.csv` 和 `water-demo/restored/gauges.csv`，应当分别看到 **17** 和 **12**。两个版本各包含两个文件，未变化的文件只存一份，因此共三个内容对象。整个演示使用合成数据。

## 从 HTTPS 获取示例数据

以下命令只访问本项目公开的两份合成雨量数据及清单。无需账号。清单网址必须指向指定格式的 JSON 文件。

~~~sh
python huoshui-0.2.0.pyz init-http https://raw.githubusercontent.com/vannoverpx-cmyk/huoshui/v0.2.0/examples/rain/manifest.json rain-vault
python huoshui-0.2.0.pyz sync rain-vault --dry-run --json
python huoshui-0.2.0.pyz sync rain-vault
python huoshui-0.2.0.pyz verify rain-vault
python huoshui-0.2.0.pyz restore rain-vault rain-copy
~~~

再执行一次同步，程序会核对本地对象并重新读取清单，无需重下文件内容。下载不完整、校验值不符或清单中途换版时，之前发布的版本仍可使用。断网不影响历史校验和恢复。已有 v0.1 本地存储库无需迁移。

[远程清单制作、HTTP 演示和通用 Python 数据源接口](docs/providers.md)。默认使用 HTTPS。只对受信任的测试环境启用明文 HTTP。请勿在网址中填写密钥或分享凭据。

## 保存自己的数据

请先用副本演练。以下示例假设 `readings` 是已有来源目录，另外两个目录尚不存在，三个目录相互独立。在虚拟环境安装发布页的 wheel，或从源码根目录执行 `python -m pip install .`。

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

恢复指定版本时，在最后一条命令后追加 `--snapshot 完整版本ID`，使用历史清单中的 64 位完整标识。每条子命令都支持 `--json`。也可以直接把命令开头的 `huoshui` 换成 `python huoshui-0.2.0.pyz`。

### 文件消失时会发生什么？

源目录少了文件或子目录，默认停止发布，返回码为 3。先执行 `huoshui sync readings-vault --dry-run --json` 阅读完整差异。确认有意移除后，复制返回的 `review` 值替换下面的 `REVIEW`。

```sh
huoshui sync readings-vault --accept-removals REVIEW
```

确认只对这次完整清单和上个版本有效。期间如果内容发生变化，必须重新检查。已保存的历史版本仍然可以恢复。请勿在定时任务里自动接受删除。

## 使用边界

- 本地同步完整读取来源，远程同步只请求缺失内容，按 SHA-256 去重，只新增尚未保存的内容。它节省写入和存储空间，仍需预留全量读取时间。
- 先写对象和清单，最后原子替换版本指针。没有变化时不会新建版本。只允许一个进程写入同一个存储库。
- 恢复目录必须是新路径。程序会检查恢复结果的每个文件。恢复不需要原目录在线。
- 返回码 0 表示成功或预览完成，1 表示操作失败，2 表示参数错误，3 表示移除被拦截，130 表示用户中断。
- 仅适用于受信任的本地文件系统。拒绝链接、特殊文件及部分跨平台冲突名称。只保存目录结构和文件内容，不保留权限、时间戳、扩展属性等元数据。
- 存储库未加密，包含本机来源路径、相对文件名和历史内容。请勿上传存储库或直接公开 JSON 输出。请另做独立备份。
- 当前保留全部版本，无自动清理、云盘适配、后台服务或图形界面。请留意空间增长。运行期间应暂停对来源的修改，不要直接用于在线数据库。

[运行与恢复](docs/operations.md) · [安全说明](SECURITY.md) · [参与贡献](CONTRIBUTING.md) · [Apache-2.0 许可证](LICENSE)
