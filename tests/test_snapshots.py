import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from huoshui import core, storage
from huoshui.cli import main
from huoshui.storage import VaultError


class Snapshots(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.src = self.base / "incoming"
        self.src.mkdir()
        self.v = self.base / "vault"
        self.out = self.base / "result"
        self.file = self.src / "水位.txt"
        self.file.write_bytes(b"0123")
        core.init(self.src, self.v)

    def run_cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            rc = main([*map(str, args), "--json"])
        return rc, json.loads(output.getvalue())

    def test_empty(self):
        self.file.unlink()
        self.assertEqual(core.history(self.v)["status"], "empty")
        with self.assertRaises(VaultError):
            core.history(self.v, verify=True)
        self.assertEqual(core.sync(self.v)["files"], 0)
        core.restore(self.v, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_same_size_and_timestamp(self):
        old = self.file.stat()
        first = core.sync(self.v)
        self.file.write_bytes(b"3210")
        os.utime(self.file, ns=(old.st_atime_ns, old.st_mtime_ns))
        second = core.sync(self.v)
        self.assertEqual(second["changes"]["modified"], [self.file.name])
        core.restore(self.v, self.out, key=first["snapshot"])
        self.assertEqual((self.out / self.file.name).read_bytes(), b"0123")
        self.assertEqual(core.history(self.v, verify=True)["objects_checked"], 2)

    def test_dedup_and_noop(self):
        (self.src / "duplicate").write_bytes(b"0123")
        self.assertEqual(core.sync(self.v)["stored_bytes"], 4)
        self.assertEqual(core.sync(self.v)["status"], "unchanged")
        self.assertEqual(len(core.history(self.v)["snapshots"]), 1)

    def test_restore_without_source(self):
        (self.src / "folder" / "empty").mkdir(parents=True)
        data = bytes(range(256)) * 8193
        (self.src / "folder" / "data").write_bytes(data)
        core.sync(self.v)
        self.src.rename(self.base / "offline")
        core.restore(self.v, self.out)
        self.assertTrue((self.out / "folder" / "empty").is_dir())
        self.assertEqual((self.out / "folder" / "data").read_bytes(), data)

    def test_deleted_source_keeps_history(self):
        key = core.sync(self.v)["snapshot"]
        self.file.unlink()
        rc, result = self.run_cli("sync", self.v)
        self.assertEqual(rc, 3)
        self.assertEqual(core.head(self.v), key)
        self.assertEqual(
            self.run_cli("sync", self.v, "--accept-removals", result["review"])[0], 0
        )
        core.restore(self.v, self.out, key=key)
        self.assertTrue((self.out / self.file.name).is_file())

    def test_approval_binds_contents(self):
        core.sync(self.v)
        self.file.unlink()
        before = core.sync(self.v, dry_run=True)
        (self.src / "unexpected").touch()
        with self.assertRaises(VaultError):
            core.sync(self.v, accept_removals=before["review"])

    def test_empty_directory_removal(self):
        (self.src / "empty").mkdir()
        core.sync(self.v)
        (self.src / "empty").rmdir()
        self.assertEqual(core.sync(self.v)["status"], "blocked")

    def test_dry_run(self):
        self.assertEqual(core.sync(self.v, dry_run=True)["status"], "preview")
        self.assertIsNone(core.head(self.v))
        self.assertEqual(list((self.v / "objects").iterdir()), [])

    def test_damaged_object(self):
        first = core.sync(self.v)
        next((self.v / "objects").iterdir()).write_bytes(b"9999")
        for action in [
            lambda: core.history(self.v, verify=True),
            lambda: core.sync(self.v),
            lambda: core.restore(self.v, self.out),
        ]:
            with self.assertRaises(VaultError):
                action()
        self.assertFalse(self.out.exists())
        self.assertEqual(core.head(self.v), first["snapshot"])

    def test_tampered_manifest(self):
        key = core.sync(self.v)["snapshot"]
        manifest = self.v / "snapshots" / (key + ".json")
        manifest.write_bytes(manifest.read_bytes() + b" ")
        self.assertEqual(self.run_cli("verify", self.v)[0], 1)

    def test_unpublished_record_not_restorable(self):
        first = core.sync(self.v)
        self.file.write_bytes(b"2")
        second = core.sync(self.v)
        storage.atomic(
            self.v / "HEAD", storage.canonical(dict(snapshot=first["snapshot"]))
        )
        self.assertEqual(
            self.run_cli("restore", self.v, self.out, "--snapshot", second["snapshot"])[
                0
            ],
            1,
        )
        self.assertFalse(self.out.exists())

    def test_sibling_writer_rejected(self):
        with storage.writer(self.v), self.assertRaises(VaultError):
            core.sync(self.v)
        core.sync(self.v)

    def test_interrupt_before_publish(self):
        key = core.sync(self.v)["snapshot"]
        self.file.write_bytes(b"new")

        def interrupt(path, data):
            if path.name == "HEAD":
                raise KeyboardInterrupt
            storage.atomic(path, data)

        with patch.object(core, "atomic", side_effect=interrupt):
            self.assertEqual(self.run_cli("sync", self.v)[0], 130)
        self.assertEqual(core.head(self.v), key)
        self.assertEqual(core.sync(self.v)["status"], "published")
        self.assertEqual(len(core.history(self.v)["snapshots"]), 2)

    def test_copy_failure(self):
        with patch.object(storage, "stream", side_effect=OSError("sensitive path")):
            rc, result = self.run_cli("sync", self.v)
        self.assertEqual(rc, 1)
        self.assertNotIn("sensitive", str(result))
        self.assertIsNone(core.head(self.v))
        self.assertEqual(list((self.v / "objects").iterdir()), [])

    def test_concurrent_edit(self):
        def edited(*args):
            self.file.write_bytes(b"mid-sync change")
            return storage.store(*args)

        with (
            patch.object(core, "store", side_effect=edited),
            self.assertRaises(VaultError),
        ):
            core.sync(self.v)
        self.assertIsNone(core.head(self.v))

    def test_source_loss(self):
        first = core.sync(self.v)
        self.src.rename(self.base / "moved")
        self.assertEqual(self.run_cli("sync", self.v)[0], 1)
        self.assertEqual(core.head(self.v), first["snapshot"])

    def test_overlap(self):
        for path in [self.src, self.src / "new", self.base]:
            with self.assertRaises(VaultError):
                core.init(self.src, path)
        core.sync(self.v)
        for path in [self.src / "nested", self.v / "other", self.base]:
            with self.assertRaises(VaultError):
                core.restore(self.v, path)

    def test_no_overwrite(self):
        core.sync(self.v)
        self.out.mkdir()
        with self.assertRaises(VaultError):
            core.restore(self.v, self.out)
        with self.assertRaises(VaultError):
            core.init(self.src, self.v)

    def test_link(self):
        try:
            (self.src / "link").symlink_to(self.file)
        except OSError:
            if os.name != "nt":
                raise
            # A directory junction tests reparse-point rejection without admin rights.
            import _winapi

            other = self.base / "separate"
            other.mkdir()
            _winapi.CreateJunction(str(other), str(self.src / "link"))
        with self.assertRaises(VaultError):
            core.sync(self.v)

    def test_portable_paths(self):
        for name in [
            "../escape",
            "/tmp",
            "Z:/x",
            "CON",
            "aux.txt",
            "one\\two",
            "a//b",
            "a.",
            "bad\x00x",
            "a/b",
            "a:stream",
        ]:
            with self.subTest(name=name), self.assertRaises(VaultError):
                core.validate_tree(dict(dirs=[name], files={}))
        for dirs in [["abc", "ABC"], ["a", "a"], ["é", "e\u0301"]]:
            with self.assertRaises(VaultError):
                core.validate_tree(dict(dirs=dirs, files={}))

    def test_pointer_cannot_escape(self):
        storage.atomic(self.v / "HEAD", storage.canonical(dict(snapshot="../outside")))
        self.assertEqual(self.run_cli("restore", self.v, self.out)[0], 1)

    def test_demo(self):
        rc, out = self.run_cli("demo", self.out)
        self.assertEqual(rc, 0)
        self.assertEqual(out["objects_checked"], 3)
        self.assertNotEqual(out["first"], out["second"])
        self.assertEqual(self.run_cli("demo", self.out)[0], 1)

    def test_cli_round_trip(self):
        for args in [
            ("init", self.src, self.out),
            ("sync", self.out),
            ("history", self.out),
            ("verify", self.out),
            ("status", self.out),
            ("restore", self.out, self.base / "recovered"),
        ]:
            self.assertEqual(self.run_cli(*args)[0], 0)

    def test_human_output(self):
        with redirect_stdout(io.StringIO()) as out:
            main(["sync", str(self.v)])
            self.file.unlink()
            main(["sync", str(self.v)])
            main(["history", str(self.v)])
        self.assertIn("blocked", out.getvalue())
        self.assertIn("removed", out.getvalue())
        self.assertIn(core.head(self.v), out.getvalue())

    def test_manifest_traversal_even_with_matching_digest(self):
        rec = dict(
            format=1, created="2026-01-01", parent=None, dirs=["../escape"], files={}
        )
        data = storage.canonical(rec)
        key = storage.digest(data)
        storage.atomic(self.v / "snapshots" / (key + ".json"), data)
        storage.atomic(self.v / "HEAD", storage.canonical(dict(snapshot=key)))
        self.assertEqual(self.run_cli("restore", self.v, self.out)[0], 1)
        self.assertFalse(self.out.exists())

    def test_parent_change_invalidates_approval(self):
        core.sync(self.v)
        self.file.unlink()
        token = core.sync(self.v, dry_run=True)["review"]
        self.file.write_bytes(b"replacement")
        core.sync(self.v)
        self.file.unlink()
        with self.assertRaises(VaultError):
            core.sync(self.v, accept_removals=token)
