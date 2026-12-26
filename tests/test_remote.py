"""Loopback fixtures only. Short-lived TLS keys never leave the test directory."""

import io
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from huoshui import core, remote
from huoshui.cli import main
from huoshui.storage import VaultError, canonical, digest

INDEX = "/series/manifest.json"


def meta(content):
    return dict(size=len(content), sha256=digest(content))


def manifest(files, dirs=None):
    return canonical(
        dict(
            format=remote.FORMAT,
            dirs=dirs or [],
            files={n: meta(b) for n, b in files.items()},
        )
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        body = self.server.payloads.get(self.path, b"")
        if (
            self.path == INDEX
            and self.server.calls.count(INDEX) > 1
            and self.server.next is not None
        ):
            body = self.server.next
        status, headers = self.server.overrides.get(
            self.path, (200, [("Content-Length", str(len(body)))])
        )
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


class RemoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.v = self.base / "vault"
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(self.server.server_close)
        self.server.calls = []
        self.server.overrides = {}
        self.server.next = None
        self.set_files({"a": b"one"})
        self.url = f"http://127.0.0.1:{self.server.server_port}" + INDEX
        if self._testMethodName.startswith("test_tls"):
            self.tls()
        thread = threading.Thread(
            target=self.server.serve_forever, args=(0.02,), daemon=True
        )
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def test_retry_after_gateway_error(self):
        core.init_http(self.url, self.v, allow_http=True)
        self.server.overrides["/series/a"] = (503, [])

        def recover(seconds):
            self.assertEqual(seconds, 1)
            self.server.overrides.clear()
            self.set_files({"a": b"new"})

        with (
            patch("huoshui.core.time.sleep", side_effect=recover) as wait,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(["sync", str(self.v), "--retries", "1"]), 0)
        wait.assert_called_once()
        self.assertEqual(self.server.calls.count(INDEX), 3)
        core.restore(self.v, self.base / "copy")
        self.assertEqual((self.base / "copy" / "a").read_bytes(), b"new")

    def test_bounded_retry_preserves_history(self):
        core.init_http(self.url, self.v, allow_http=True)
        first = core.sync(self.v)
        for status in (502, 503, 504):
            self.server.overrides[INDEX] = (status, [])
            with (
                patch("huoshui.core.time.sleep") as wait,
                self.assertRaises(VaultError),
            ):
                core.sync(self.v, retries=3)
            self.assertEqual(
                [item.args for item in wait.call_args_list], [(1,), (2,), (4,)]
            )
        self.assertEqual(core.head(self.v), first["snapshot"])
        core.history(self.v, verify=True)

    def test_no_implicit_or_unsafe_retries(self):
        core.init_http(self.url, self.v, allow_http=True)
        for code, headers, retries in [
            (503, [], 0),
            (503, [("Retry-After", "100")], 3),
            (429, [], 3),
            (404, [], 3),
        ]:
            self.server.overrides[INDEX] = (code, headers)
            with (
                patch("huoshui.core.time.sleep") as wait,
                self.assertRaises(VaultError),
            ):
                core.sync(self.v, retries=retries)
            wait.assert_not_called()
        for bad in (-1, 4, True):
            with self.assertRaises(VaultError):
                core.sync(self.v, retries=bad)

    def test_cancel_during_backoff(self):
        core.init_http(self.url, self.v, allow_http=True)
        self.server.overrides[INDEX] = (502, [])
        with (
            patch("huoshui.core.time.sleep", side_effect=KeyboardInterrupt),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(["sync", str(self.v), "--retries", "2"]), 130)
        self.assertIsNone(core.head(self.v))

    def set_files(self, files, dirs=None):
        self.server.payloads = {INDEX: manifest(files, dirs)}
        self.server.payloads.update(
            {"/series/" + quote(n): v for n, v in files.items()}
        )

    def tls(self):
        tool = shutil.which("openssl")
        if not tool and os.name == "nt":
            tool = shutil.which(
                "openssl", path=str(Path(os.environ["PROGRAMFILES"]) / "Git/usr/bin")
            )
        if not tool:
            self.skipTest("TLS fixtures require OpenSSL")
        cfg = self.base / "openssl.cnf"
        cfg.write_text(
            "[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n[dn]\nCN=localhost\n[ext]\nsubjectAltName=IP:127.0.0.1\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature,keyEncipherment,keyCertSign\n",
            encoding="ascii",
        )
        key = self.base / "test.key"
        self.cert = self.base / "test.crt"
        subprocess.run(
            [
                tool,
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-config",
                str(cfg),
                "-keyout",
                str(key),
                "-out",
                str(self.cert),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.cert, key)
        self.server.socket = ctx.wrap_socket(self.server.socket, server_side=True)
        self.url = self.url.replace("http:", "https:")

    def cli(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            rc = main([*map(str, args), "--json"])
        return rc, json.loads(out.getvalue())

    def test_tls_verified(self):
        core.init_http(self.url, self.v)
        ctx = ssl.create_default_context(cafile=str(self.cert))
        with patch.object(ssl, "create_default_context", return_value=ctx):
            self.assertEqual(core.sync(self.v)["status"], "published")
        self.assertEqual(self.server.calls, [INDEX, "/series/a", INDEX])

    def test_tls_untrusted(self):
        core.init_http(self.url, self.v)
        with self.assertRaisesRegex(VaultError, "TLS"):
            core.sync(self.v)
        self.assertIsNone(core.head(self.v))

    def test_plaintext_opt_in(self):
        with self.assertRaises(VaultError):
            core.init_http(self.url, self.v)
        self.assertFalse(self.v.exists())
        self.assertEqual(self.cli("init-http", self.url, self.v, "--allow-http")[0], 0)
        self.assertEqual(self.cli("sync", self.v)[1]["status"], "published")

    def test_dedup_unicode_empty_and_restore_offline(self):
        self.set_files(
            {"a": b"one", "dup": b"one", "sub/水 #%.csv": b"two", "zero": b""},
            ["empty", "sub"],
        )
        core.init_http(self.url, self.v, allow_http=True)
        self.assertEqual(core.sync(self.v, dry_run=True)["status"], "preview")
        self.assertEqual(self.server.calls, [INDEX])
        result = core.sync(self.v)
        self.assertEqual(result["stored_bytes"], 6)
        self.assertEqual(len(self.server.calls), 6)
        self.assertNotIn("/series/dup", self.server.calls)
        self.server.calls.clear()
        self.assertEqual(core.sync(self.v)["status"], "unchanged")
        self.assertEqual(self.server.calls, [INDEX, INDEX])
        with patch.object(remote.HTTPSource, "_read", side_effect=AssertionError):
            core.restore(self.v, self.base / "new")
            self.assertEqual(core.history(self.v, verify=True)["objects_checked"], 3)
        self.assertEqual((self.base / "new" / "sub" / "水 #%.csv").read_bytes(), b"two")
        self.assertTrue((self.base / "new" / "empty").is_dir())

    def test_delta_and_review(self):
        core.init_http(self.url, self.v, allow_http=True)
        prev = core.sync(self.v)["snapshot"]
        self.set_files({"a": b"one", "b": b"two"})
        self.server.calls.clear()
        self.assertEqual(core.sync(self.v)["stored_bytes"], 3)
        self.assertEqual(self.server.calls, [INDEX, "/series/b", INDEX])
        self.set_files({"b": b"two"})
        review = core.sync(self.v)
        self.assertEqual(review["status"], "blocked")
        self.set_files({"b": b"six"})
        with self.assertRaises(VaultError):
            core.sync(self.v, accept_removals=review["review"])
        self.set_files({"b": b"two"})
        core.sync(self.v, accept_removals=review["review"])
        core.restore(self.v, self.base / "first", key=prev)

    def test_interrupted_retry(self):
        self.set_files({"a": b"one", "b": b"two"})
        core.init_http(self.url, self.v, allow_http=True)
        self.server.payloads["/series/b"] = b"bad"
        with self.assertRaises(VaultError):
            core.sync(self.v)
        self.assertIsNone(core.head(self.v))
        self.server.calls.clear()
        self.server.payloads["/series/b"] = b"two"
        self.assertEqual(core.sync(self.v)["stored_bytes"], 3)
        self.assertEqual(self.server.calls, [INDEX, "/series/b", INDEX])

    def test_changed_generation(self):
        core.init_http(self.url, self.v, allow_http=True)
        prev = core.sync(self.v)["snapshot"]
        self.server.calls.clear()
        self.set_files({"a": b"two"})
        self.server.next = manifest({"a": b"six"})
        with self.assertRaisesRegex(VaultError, "manifest changed"):
            core.sync(self.v)
        self.assertEqual(core.head(self.v), prev)
        self.assertEqual(len(core.history(self.v)["snapshots"]), 1)

    def test_bad_framing_and_status(self):
        core.init_http(self.url, self.v, allow_http=True)
        for status, headers in [
            (302, [("Location", self.url)]),
            (404, []),
            (503, []),
            (206, []),
            (200, []),
            (200, [("Content-Length", "3"), ("Transfer-Encoding", "chunked")]),
            (200, [("Content-Length", "3")] * 2),
            (200, [("Content-Length", "2")]),
            (200, [("Content-Length", "4")]),
            (200, [("Content-Length", "3"), ("Content-Encoding", "gzip")]),
            (200, [("Content-Length", "3"), ("Content-Range", "bytes 0-2/9")]),
        ]:
            with self.subTest(status=status, headers=headers):
                self.server.overrides["/series/a"] = (status, headers)
                self.server.calls.clear()
                self.assertEqual(self.cli("sync", self.v)[0], 1)
                self.assertEqual(self.server.calls, [INDEX, "/series/a"])
                self.assertIsNone(core.head(self.v))

    def test_truncated(self):
        core.init_http(self.url, self.v, allow_http=True)
        self.server.payloads["/series/a"] = b"on"
        self.server.overrides["/series/a"] = (200, [("Content-Length", "3")])
        self.assertEqual(self.cli("sync", self.v)[0], 1)
        self.assertEqual(list((self.v / "objects").iterdir()), [])

    def test_chunked(self):
        core.init_http(self.url, self.v, allow_http=True)
        self.server.overrides["/series/a"] = (200, [("Transfer-Encoding", "chunked")])
        for broken in [
            b"3\r\none\r\n",
            b"4\r\none!\r\n0\r\n\r\n",
            b"2\r\non\r\n0\r\n\r\n",
        ]:
            self.server.payloads["/series/a"] = broken
            self.assertEqual(self.cli("sync", self.v)[0], 1)
        self.server.payloads["/series/a"] = b"3\r\none\r\n0\r\n\r\n"
        self.assertEqual(core.sync(self.v)["status"], "published")

    def test_limits(self):
        core.init_http(self.url, self.v, allow_http=True, max_bytes=2)
        with self.assertRaisesRegex(VaultError, "budget"):
            core.sync(self.v)
        with (
            patch.object(remote, "INDEX_LIMIT", 5),
            self.assertRaisesRegex(VaultError, "length"),
        ):
            core.sync(self.v)
        self.assertEqual(self.server.calls, [INDEX, INDEX])

    def test_url_privacy(self):
        for value in [
            self.url + "?private=test",
            self.url + "#secret",
            self.url.replace("127", "private" + "@127"),
            "file:///host",
            "https://host/../bad",
            "https://host/a%2fb",
            "https://host:99999/test",
            "https://host:0/test",
        ]:
            rc, out = self.cli("init-http", value, self.v, "--allow-http")
            self.assertEqual(rc, 1)
            self.assertNotIn("private", str(out))
            self.assertFalse(self.v.exists())

    def test_malformed_inputs(self):
        core.init_http(self.url, self.v, allow_http=True)
        bad = dict(
            format=remote.FORMAT,
            files={"a": meta(b"x"), "b": dict(meta(b"x"), size=3)},
            dirs=[],
        )
        for body in [
            b"{}",
            b"[]",
            b"\xff",
            b'{"x":1,"x":2}',
            manifest({"../other": b"x"}),
            manifest({"https://other": b"x"}),
            manifest({"q": b"", "Q": b""}),
            canonical(bad),
            manifest({"sub/q": b"1"}),
            manifest({}, ["z", "a"]),
        ]:
            self.server.payloads[INDEX] = body
            self.server.calls.clear()
            self.assertEqual(self.cli("sync", self.v)[0], 1)
            self.assertEqual(self.server.calls, [INDEX])

    def test_manifest_export(self):
        folder = self.base / "folder"
        folder.mkdir()
        (folder / "水.txt").write_bytes(b"abc")
        rc, out = self.cli("manifest", folder)
        self.assertEqual(rc, 0)
        self.assertEqual(out, json.loads(manifest({"水.txt": b"abc"})))
        self.assertNotIn(str(self.base), str(out))

    def test_custom_provider(self):
        class Synthetic:
            def index(self):
                return {"sensor": meta(b"test")}, []

            def copy_to(self, name, out):
                out.write(b"test")

            def confirm(self):
                pass

        source = self.base / "empty"
        source.mkdir()
        core.init(source, self.v)
        self.assertEqual(core.capture(self.v, Synthetic())["status"], "published")
        core.restore(self.v, self.base / "result")
        self.assertEqual((self.base / "result" / "sensor").read_bytes(), b"test")

    def test_export_no_overwrite_or_self_reference(self):
        src = self.base / "data"
        src.mkdir()
        (src / "水").write_bytes(b"test")
        target = self.base / "manifest.json"
        self.assertEqual(self.cli("manifest", src, "--output", target)[0], 0)
        expected = manifest({"水": b"test"})
        self.assertEqual(target.read_bytes(), expected)
        self.assertEqual(self.cli("manifest", src, "--output", target)[0], 1)
        self.assertEqual(target.read_bytes(), expected)
        self.assertEqual(
            self.cli("manifest", src, "--output", src / "index.json")[0], 1
        )
        self.assertFalse((src / "index.json").exists())

    def test_example_bytes(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "rain"
        index = (path / "manifest.json").read_bytes()
        files, dirs = remote.parse_manifest(index, 1024)
        self.assertFalse(dirs)
        self.assertEqual(set(files), {"gauges.csv", "units.txt"})
        for name, entry in files.items():
            self.assertEqual(meta((path / name).read_bytes()), entry)

    def test_tls_hostname(self):
        core.init_http(self.url.replace("127.0.0.1", "localhost"), self.v)
        ctx = ssl.create_default_context(cafile=str(self.cert))
        with (
            patch.object(ssl, "create_default_context", return_value=ctx),
            self.assertRaisesRegex(VaultError, "TLS"),
        ):
            core.sync(self.v)

    def test_manifest_limit(self):
        self.server.overrides[INDEX] = (
            200,
            [("Content-Length", str(remote.INDEX_LIMIT + 1))],
        )
        core.init_http(self.url, self.v, allow_http=True)
        self.assertEqual(self.cli("sync", self.v)[0], 1)
        self.assertIsNone(core.head(self.v))

    def test_no_network_on_corrupt_config(self):
        core.init_http(self.url, self.v, allow_http=True)
        p = self.v / "config.json"
        bad = json.loads(p.read_bytes())
        bad["allow_http"] = "true"
        p.write_bytes(canonical(bad))
        self.assertEqual(self.cli("sync", self.v)[0], 1)
        self.assertEqual(self.server.calls, [])

    def test_remote_to_local_never_overwrites(self):
        core.init_http(self.url, self.v, allow_http=True)
        core.sync(self.v)
        path = self.base / "private"
        path.mkdir()
        (path / "a").write_bytes(b"original")
        self.assertEqual(self.cli("restore", self.v, path)[0], 1)
        self.assertEqual((path / "a").read_bytes(), b"original")

    def test_blocked_does_not_fetch(self):
        core.init_http(self.url, self.v, allow_http=True)
        core.sync(self.v)
        self.set_files({"other": b"three"})
        self.server.calls.clear()
        self.assertEqual(self.cli("sync", self.v)[0], 3)
        self.assertEqual(self.server.calls, [INDEX])
