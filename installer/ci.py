"""Select affected checks and exercise a disposable package without changing release versions."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote

import pack
import release
import smoke

# Playwright 1.59.1 ships Chromium headless shell for Ubuntu 24.04.
LINUX = "ubuntu-24.04"
CI_DIR = pack.ROOT / "dist" / "ci"


def plan(paths):
    def changed(*prefixes):
        return any(p.startswith(prefixes) for p in paths)
    workflow = changed(".github/workflows/ci.yml", "installer/ci.py")
    platforms = workflow or changed("installer/bin/", "installer/lib/", "installer/package", "installer/check.py",
                                    "installer/smoke.py", "installer/pack.py")
    panel = workflow or changed("assets/review-panel", "scripts/view.py", "scripts/panels.py",
                                "scripts/review.py", "tests/test_shop", "tests/test_panel")
    export = workflow or changed("assets/fonts/", "assets/vendor/", "package.json", "scripts/workpill",
                                 "scripts/export", "scripts/font", "scripts/browser", "scripts/rendered",
                                 "scripts/html2pptx", "installer/smoke.py")
    package = platforms or panel or export or changed("SKILL.md", "LICENSE", "assets/", "scripts/",
                            "agents/", "references/", "参考库.html", "installer/catalog", "installer/audit.py")
    return {"package": package, "panel": panel, "export": export,
            "release": workflow or changed("installer/", "tests/test_release"),
            "platforms": [LINUX, "macos-latest", "windows-latest"] if platforms else [LINUX]}


def docs():
    for path in [*Path(".").glob("*.md"), *Path("references").glob("*.md")]:
        if path.name in ("AGENTS.md", "npm运营手册.md"):
            continue
        for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding="utf-8")):
            if "://" not in target and not target.startswith("#"):
                if not (path.parent / unquote(target.split("#")[0])).exists():
                    raise ValueError(f"{path} 链接失效 {target}")


def build(out):
    config = json.loads((pack.HERE / "catalog.json").read_bytes())
    pkg = json.loads((pack.HERE / "package.json").read_bytes())
    lock = json.loads((pack.HERE / "package-lock.json").read_bytes())
    version = pkg["version"]
    if not version == lock["version"] == lock["packages"][""]["version"] == config[pack.NAME]["version"]:
        raise ValueError("安装器与清单版本不一致")
    pack.build(out, config, pkg, include_fonts=False, lock=lock)
    release.verify_archives(out, config[pack.NAME], {}, False)
    return out / release.tgz(pkg["name"], version)


def exercise(path, core):
    version = json.loads((pack.HERE / "package.json").read_bytes())["version"]
    subprocess.run([sys.executable, str(pack.HERE / "check.py"), str(path)], check=True)
    smoke.exercise(version, local=path, core=core)


def downloaded_package():
    path, = CI_DIR.glob("*.tgz")
    if path.is_symlink() or pack.digest(path) != os.environ["PACKAGE_SHA256"]:
        raise ValueError("下载的 CI 安装包与已通过检查的文件不一致")
    return path


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        base = os.environ["BASE_SHA"]
        if not re.fullmatch("[0-9a-f]{40}", base) or base == "0" * 40:
            base = "HEAD^"
        paths = subprocess.check_output(["git", "diff", "--name-only", "-z", base, "HEAD"]).decode().split("\0")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            for k, v in plan(paths).items():
                print(f"{k}={json.dumps(v)}", file=out)
        docs()
    elif sys.argv[1] == "build":
        path = build(CI_DIR)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print(f"sha256={pack.digest(path)}", file=out)
    elif sys.argv[1] == "install":
        exercise(downloaded_package(), "--export" in sys.argv)
    elif sys.argv[1] == "package":
        with TemporaryDirectory() as tmp:
            exercise(build(Path(tmp)), "--export" in sys.argv)
    else:
        raise SystemExit("需要 plan、build、install 或 package")
