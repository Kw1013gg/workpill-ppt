"""Changing the panel design must preserve a genuine earlier sample selection."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review


class PanelUpgradeTest(unittest.TestCase):
    def test_upgrade_and_changed_samples(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "方向.json"
            directions = {}
            for letter, color in zip("ABC", ("red", "green", "blue")):
                filename = f"{letter}.png"
                Image.new("RGB", (16, 9), color).save(root / filename)
                directions[letter] = {"name": letter, "reason": "测试说明", "pages": [filename]}
            manifest.write_text(json.dumps({
                "title": "单页测试", "roles": ["封面"], "brief": "选封面", "directions": directions,
            }), encoding="utf-8")
            _, record, payload = review.load_review(manifest)
            legacy = ('<title>旧版</title><script type="application/json" id="content">'
                      + json.dumps(payload) + '</script>').encode()
            revision = sha256(legacy).hexdigest()[:16]
            archived = root / f"方向-代表页-{revision}.html"
            archived.write_bytes(legacy)
            old = {"project": str(manifest.resolve()), "revision": revision,
                   "roles": ["封面"], "choices": ["B"], "reply": "选 B"}
            record.write_text(json.dumps(old))
            self.assertEqual(review.ready(manifest), old)

            def show():
                with patch.object(sys, "argv", ["review", "show", str(manifest)]), redirect_stdout(StringIO()):
                    review.main()

            archived.write_bytes(legacy + b" ")
            with self.assertRaises(ValueError):
                review.ready(manifest)
            archived.write_bytes(legacy)
            show()
            upgraded = review.ready(manifest)
            self.assertNotEqual(upgraded["revision"], revision)
            self.assertEqual(upgraded["choices"], ["B"])
            self.assertEqual(upgraded["reply"], "选 B")

            Image.new("RGB", (16, 9), "orange").save(root / "B.png")
            with self.assertRaises(ValueError):
                review.ready(manifest)
            show()
            with self.assertRaisesRegex(ValueError, "尚待用户选择"):
                review.ready(manifest)


if __name__ == "__main__":
    unittest.main()
