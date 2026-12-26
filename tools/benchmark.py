"""Run with an installed HuoShui. Add --large for a 10 GiB temporary vault."""

import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from huoshui import core


def run(count, size):
    def block(i):
        return i.to_bytes(4, "big") * (size // 4)

    def meta(i):
        return dict(size=size, sha256=hashlib.sha256(block(i)).hexdigest())

    files = {f"{i}.bin": meta(i) for i in range(count)}
    metrics = {}
    offset = 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            key = self.path[1:]
            if key == "manifest.json":
                data = json.dumps(
                    dict(format="huoshui-http-v1", dirs=[], files=files)
                ).encode()
                metrics["manifest_bytes"] += len(data)
            elif key in files:
                data = block(offset if key == "0.bin" else int(key[:-4]))
                metrics["payload_bytes"] += len(data)
                metrics["payload_gets"] += 1
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with (
        TemporaryDirectory() as temp,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        vault = Path(temp) / "vault"
        core.init_http(
            f"http://127.0.0.1:{server.server_port}/manifest.json",
            vault,
            allow_http=True,
        )
        for stage, expected in (("first", count), ("one", 1), ("repeat", 0)):
            if stage == "one":
                offset = count
                files["0.bin"] = meta(offset)
            metrics.update(payload_bytes=0, manifest_bytes=0, payload_gets=0)
            start = perf_counter()
            result = core.sync(vault)
            elapsed = round(perf_counter() - start, 3)
            assert metrics["payload_gets"] == expected
            assert metrics["payload_bytes"] == expected * size == result["stored_bytes"]
            assert result["status"] == ("published" if expected else "unchanged")
            print(
                json.dumps(
                    dict(
                        stage=stage,
                        files=count,
                        file_bytes=size,
                        seconds=elapsed,
                        **metrics,
                    )
                ),
                flush=True,
            )
        server.shutdown()
        core.history(vault, verify=True)
        assert len(list((vault / "objects").iterdir())) == count + 1


if __name__ == "__main__":
    run(1024, 10 * 1024**2) if "--large" in sys.argv else run(32, 65536)
