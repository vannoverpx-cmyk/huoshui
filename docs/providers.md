# Read-only sources · 只读数据源

## Fetch a published dataset

A provider lists the files in one generation, produces bytes on request and confirms that the generation is still current. The vault owns all storage, verification, removal review and publication. The CLI ships with local and HTTP(S) providers.

With the v0.2.0 wheel installed, try the synthetic, public rain example. These commands intentionally contact GitHub.

```sh
huoshui init-http https://raw.githubusercontent.com/vannoverpx-cmyk/huoshui/v0.2.0/examples/rain/manifest.json rain-vault
huoshui sync rain-vault --dry-run --json
huoshui sync rain-vault
huoshui sync rain-vault
huoshui verify rain-vault
huoshui restore rain-vault rain-copy
```

The second sync should report `unchanged` and zero stored bytes. It fetches the manifest twice, verifies local objects and requests no dataset files. Verification and restore need no network. Initialization validates and records the URL locally without testing connectivity. A preview reads one manifest and no payloads.

## Host a dataset

Use a dedicated directory containing **only public files**. Hidden files are included. Generate the manifest to a new path outside the source. Copy it alongside the data as the last publication step. For a local demonstration in a clean workspace:

```sh
python -c "from pathlib import Path; d=Path('public-sample'); d.mkdir(); (d/'a.txt').write_bytes(b'hello')"
huoshui manifest public-sample --output manifest.json
python -c "from pathlib import Path; Path('manifest.json').rename('public-sample/manifest.json')"
python -m http.server 8765 --bind 127.0.0.1 --directory public-sample
```

In another terminal, use a new vault:

```sh
huoshui init-http http://127.0.0.1:8765/manifest.json local-test --allow-http --max-bytes 1024
huoshui sync local-test
huoshui verify local-test
```

Stop the example server with Ctrl+C. Keep your published manifest out of the source when generating the next version. Never run the sample server over a home directory or vault. For deployment, use a trusted static HTTPS host, prefer immutable generation paths, and avoid changing files in place.

### Wire format

The manifest is a UTF-8 JSON object. Relative paths are case-sensitive, with slash separators. Include all directories, including empty ones, in sorted order. The following example describes a five-byte file with no newline.

```json
{
  "format": "huoshui-http-v1",
  "dirs": ["measurements"],
  "files": {
    "measurements/a.txt": {
      "size": 5,
      "sha256": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    }
  }
}
```

- Set the trusted origin once. The manifest URL needs an ASCII host and a simple absolute path of letters, digits, dots, underscores, tildes and hyphens separated by slashes. Credentials, queries, fragments and redirects are refused. Use no secrets anywhere in the URL.
- Each payload path is resolved beneath the manifest directory on that origin. Unicode file names are percent-encoded by the client. Do not pre-encode paths. Remote documents cannot specify arbitrary URLs, import code or supply headers.
- Use HTTP 200 with a single Content-Length or chunked transfer coding. Send uncompressed bytes. Range responses, redirects and content transformations are rejected. HTTPS verifies the system trust chain and subject alternative name. Plain HTTP requires explicit opt-in.
- Limits include 8 MiB for the manifest, 128 path components, 4096 encoded path characters, a 30-second socket timeout and an elapsed-time check between reads. The default 10 GiB logical dataset budget counts all files including duplicates. Set a different positive integer with `--max-bytes` at initialization.
- Hashes detect byte mismatches. The publisher is trusted to describe the intended dataset. A server controlling both manifest and payloads can publish a new matching pair. There are no signatures, freshness guarantees or rollback prevention.
- When files disappear, inspect the JSON preview before passing an explicit review value. A changed tree invalidates approval. When a download fails, rerun sync. Validated complete objects are reused. Partial objects are never accepted. There is no byte-range resume.
- Concurrent changes that alter the final manifest abort publication. Reverting the manifest between reads or serving stale cached responses may be undetectable. Prefer versioned immutable hosting.

## Python adapter interface

Implement the structural `huoshui.sources.Source` protocol. Use one new instance for each capture. The following example uses trusted in-process code and synthetic bytes. Run it in a fresh directory.

```python
import hashlib
from pathlib import Path
from huoshui import core


class Instrument:
    data = b"17\n"

    def index(self):
        meta = {"size": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest()}
        return {"reading.txt": meta}, []

    def copy_to(self, name, output):
        output.write(self.data)

    def confirm(self):
        pass  # The sample bytes are immutable.


Path("input").mkdir()
core.init("input", "archive")
print(core.capture("archive", Instrument()))
```

`index()` supplies safe paths, lengths, digests and directory names. The engine calls `copy_to` once per missing digest, stages and hashes those bytes itself, and calls `confirm()` before publication. A mutable source must recheck its original generation in `confirm` and raise `huoshui.storage.VaultError` with a safe message on drift. A blocked or preview capture performs no writes and does not invoke confirmation.

The explicit Python API uses the caller-supplied provider for that invocation only. The CLI continues to use the vault's configured provider. Keep one dataset per vault. Never load adapters from untrusted manifests.

## 中文使用要点

- `init-http 清单网址 存储库` 保存配置，不联网。首次 `sync` 才拉取清单和文件。输入的是清单网址，不是网页、网盘分享链接或单个文件下载地址。
- 远程清单写相对路径、文件长度及小写 SHA-256。文件位于清单同一目录或其子目录。使用 `manifest 数据目录 --output 新文件` 生成，先发布文件，最后发布清单。源目录只放可公开的数据，隐藏文件也会参与。
- 默认要求 HTTPS。临时本机测试可以用 `--allow-http`。禁止在网址里放凭据。目录名和文件名将发往你指定的站点。请只信任自己选择的来源，勿把用户提交的任意网址交给后台服务执行。
- 清单最大 8 MiB，默认数据量上限 10 GiB，按逻辑字节而非本次下载量计算。初始化可用 `--max-bytes` 设置。服务端须明确响应长度或使用分块传输，不能重定向或自动压缩。
- 预览只读清单。正常同步在最后再次取清单，若文件大小、摘要或相对路径发生变化，保留上一个已发布版本。重试复用已校验的完整对象，未完成的单个文件从头传输。已发布版本可断网校验和恢复。
- 上面的 Python 示例展示自定义数据源。接口只需列出清单、写出指定文件、确认来源没有换版。插件是受信任的本地代码，远程清单不能指定插件。
