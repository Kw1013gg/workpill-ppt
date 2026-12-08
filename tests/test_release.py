"""No registry, npm writes or GitHub credentials are used by these checks."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
import release as r


class PublishTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(r, "DIST", root))
        self.folder = root / "v0.1.1"
        self.folder.mkdir()
        self.pkg = self.folder / r.tgz(r.PRODUCT, "0.1.1")
        self.pkg.write_bytes(b"verified package")
        archive = self.folder / "workpill-ppt.zip"
        archive.write_bytes(b"verified zip")
        self.checksum = r.integrity(self.pkg)
        hashes = {p.name: r.pack.digest(p) for p in [self.pkg, archive]}
        (self.folder / "SHA256SUMS").write_text(r.sums(hashes))
        r.pack.write(self.folder / "release.json", {
            "version": "0.1.1", "previous": "0.1.0", "fontVersion": "0.1.0",
            "previousFont": "0.1.0", "newFonts": False, "inputs": {}, "sha256": hashes,
            "files": {self.pkg.name: self.checksum, archive.name: hashes[archive.name]}
        })
        r.pack.write(self.folder / "local.json", {"sha256": hashes})
        self.product = {"dist-tags": {"latest": "0.1.0"}, "versions": {}}
        fonts = {"versions": {"0.1.0": {"dist": {"integrity": "font"}}}}
        stack.enter_context(patch.object(r.audit, "snapshot", return_value={}))
        self.commit = stack.enter_context(patch.object(r, "verified_commit", return_value="a" * 40))
        stack.enter_context(patch.object(r, "registry", side_effect={r.PRODUCT:self.product, r.pack.FONT_NAME:fonts}.__getitem__))
        self.npm = stack.enter_context(patch.object(r, "npm", side_effect=self.apply_npm))
        self.smoke = stack.enter_context(patch.object(r.smoke, "exercise"))
        self.download = stack.enter_context(patch.object(r, "verify_download"))
        stack.enter_context(patch.object(sys.stdin, "isatty", return_value=True))
        self.confirm = stack.enter_context(patch("builtins.input", return_value="0.1.1"))

    def apply_npm(self, action, *args):
        if action == "publish":
            self.assertIn("next", args)
            if "--dry-run" not in args:
                self.product["versions"]["0.1.1"] = {"dist": {"integrity": self.checksum}}
                self.product["dist-tags"]["next"] = "0.1.1"
        elif action == "dist-tag":
            self.product["dist-tags"]["latest"] = "0.1.1"
        else:
            self.fail(action)

    def test_confirmation_and_changed_files(self):
        self.confirm.return_value = ""
        with self.assertRaisesRegex(ValueError, "取消"):
            r.publish("0.1.1", "next")
        self.pkg.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "发生变化"):
            r.publish("0.1.1", "next")
        self.npm.assert_not_called()

    def test_stages_and_recovery(self):
        r.publish("0.1.1", "next")
        r.publish("0.1.1", "next")
        self.assertEqual(self.npm.call_count, 2)  # dry-run and one actual publication
        self.smoke.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            r.publish("0.1.1", "verify-next")
        with self.assertRaises(FileNotFoundError):
            r.publish("0.1.1", "promote")
        self.assertEqual(self.product["dist-tags"]["latest"], "0.1.0")
        self.smoke.side_effect = None
        r.publish("0.1.1", "verify-next")
        r.publish("0.1.1", "promote")
        r.publish("0.1.1", "promote")
        r.publish("0.1.1", "verify-latest")
        self.assertEqual([c.args[0] for c in self.npm.call_args_list], ["publish", "publish", "dist-tag"])
        self.smoke.assert_called_with("0.1.1", tag=None)
        self.download.assert_called_with(self.pkg, "latest")

    def test_registry_conflicts(self):
        self.product["versions"]["0.1.1"] = {"dist": {"integrity": "other"}}
        with self.assertRaisesRegex(ValueError, "其他内容"):
            r.publish("0.1.1", "next")
        self.product["dist-tags"]["latest"] = "0.2.0"
        with self.assertRaisesRegex(ValueError, "发布顺序"):
            r.publish("0.1.1", "next")
        self.npm.assert_not_called()

    def test_wrong_commit_and_moved_next(self):
        r.publish("0.1.1", "next")
        r.publish("0.1.1", "verify-next")
        self.npm.reset_mock()
        self.product["dist-tags"]["next"] = "0.2.0"
        with self.assertRaisesRegex(ValueError, "next"):
            r.publish("0.1.1", "promote")
        self.commit.return_value = "b" * 40
        with self.assertRaisesRegex(ValueError, "另一提交"):
            r.publish("0.1.1", "promote")
        self.npm.assert_not_called()

    def test_archive_boundaries(self):
        for name in ("../outside", "a/../../b", "/private", "C:/file", "a\\b", "a//b"):
            with self.assertRaises(ValueError):
                r.audit.safe_name(name)
        with self.assertRaisesRegex(ValueError, "非空"):
            r.pack.build(self.folder, {}, {})

    def test_version(self):
        self.assertEqual(r.bump("0.1.0", "patch"), "0.1.1")
        with self.assertRaises(ValueError):
            r.numbers("0.1.1/../other")


if __name__ == "__main__":
    unittest.main()
