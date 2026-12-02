"""Publishing must keep the validated bytes and require the maintainer's confirmation."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
import release


class PublishTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        stack.enter_context(redirect_stdout(io.StringIO()))
        root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(release, "DIST", root))
        self.folder = root / "v0.1.2"
        self.folder.mkdir()
        self.pkg = self.folder / release.tgz(release.PRODUCT, "0.1.2")
        self.pkg.write_bytes(b"verified package")
        archive = self.folder / "workpill-ppt.zip"
        archive.write_bytes(b"verified zip")
        self.checksum = release.integrity(self.pkg)
        release.pack.write(self.folder / "release.json", {
            "version": "0.1.2", "previous": "0.1.1", "fontVersion": "0.1.0", "newFonts": False,
            "files": {self.pkg.name: self.checksum, archive.name: release.pack.digest(archive)}
        })
        self.product = {"dist-tags": {"latest": "0.1.0"}, "versions": {}}
        self.fonts = {"versions": {"0.1.0": {"dist": {"integrity": "font"}}}}
        self.read = stack.enter_context(patch.object(release, "registry", side_effect={
            release.PRODUCT: self.product, release.pack.FONT_NAME: self.fonts}.__getitem__))
        self.npm = stack.enter_context(patch.object(release, "npm", side_effect=self.apply_npm))
        self.smoke = stack.enter_context(patch.object(release, "smoke_registry"))
        stack.enter_context(patch.object(sys.stdin, "isatty", return_value=True))
        self.confirm = stack.enter_context(patch("builtins.input", return_value="0.1.2"))

    def apply_npm(self, action, *args):
        if action == "publish":
            self.product["versions"]["0.1.2"] = {"dist": {"integrity": self.checksum}}
        elif action == "dist-tag":
            self.product["dist-tags"]["latest"] = "0.1.2"
        else:
            self.fail(action)

    def test_confirmation_and_changed_files(self):
        self.confirm.return_value = ""
        release.publish("0.1.2")
        self.read.assert_not_called()
        self.pkg.write_bytes(b"changed after verification")
        with self.assertRaisesRegex(ValueError, "产物发生变化"):
            release.publish("0.1.2")
        self.npm.assert_not_called()

    def test_retry_after_public_smoke_failure(self):
        self.smoke.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            release.publish("0.1.2")
        self.assertEqual(self.product["dist-tags"]["latest"], "0.1.0")
        self.smoke.side_effect = None
        release.publish("0.1.2")
        release.publish("0.1.2")
        self.assertEqual([call.args[0] for call in self.npm.call_args_list], ["publish", "dist-tag"])
        self.smoke.assert_called_with("0.1.0", "0.1.2")

    def test_registry_conflicts(self):
        self.product["versions"]["0.1.2"] = {"dist": {"integrity": "other"}}
        with self.assertRaisesRegex(ValueError, "其他内容"):
            release.publish("0.1.2")
        self.product["dist-tags"]["latest"] = "0.2.0"
        with self.assertRaisesRegex(ValueError, "发布顺序"):
            release.publish("0.1.2")
        self.npm.assert_not_called()
