"""Run both generated previews in Chromium without opening the system browser."""
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import panels
import view

SHOP = "https://work-pill.com/shop"


class ShopTest(unittest.TestCase):
    def test_system_open(self):
        with patch.object(view.sys, "platform", "darwin"), patch.object(view.subprocess, "run") as launch:
            view.open_website()
            self.assertEqual(launch.call_args.args[0], ["/usr/bin/open", SHOP])

    def test_offline_and_launcher_failure(self):
        item = {"label": "预览", "image": "data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="}
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for kind in ({"groups": [{"title": "A", "pages": [item]}]}, {"pages": [item], "files": []}):
                for key in ("", "test-key"):
                    path = Path(tmp) / f"{len(paths)}.html"
                    path.write_bytes(panels.panel({"title": "样张", "note": "", **kind}, view_key=key))
                    paths.append(path.as_uri())
            subprocess.run(["node", "-e", """
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(4000);
    await page.addInitScript(() => {
      window.calls = [];
      window.fetch = async (url, opts) => {window.calls.push([url, opts.method, opts.headers['X-Workpill-View']]);return {status:503};};
      Object.defineProperty(navigator, 'clipboard', {value:{writeText: async t => window.copied=t}});
    });
    for (const url of process.argv.slice(2)) {
      await page.goto(url);
      assert.deepEqual(await page.evaluate(() => window.calls), []);
      await page.locator('#website').click();
      assert.equal(await page.getByLabel('官网地址').inputValue(), process.argv[1]);
      await page.getByText('复制网址', {exact:true}).click();
      assert.equal(await page.evaluate(() => window.copied), process.argv[1]);
      const key = await page.locator('meta[name=workpill-view]').getAttribute('content');
      assert.deepEqual(await page.evaluate(() => window.calls), key ? [['/open-website','POST',key]] : []);
    }
  } finally {await browser.close();}
})().catch(e => {console.error(e);process.exitCode=1});
""", SHOP, *paths], check=True)


if __name__ == "__main__":
    unittest.main()
