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
            "platforms": ["ubuntu-latest", "macos-latest", "windows-latest"] if platforms else ["ubuntu-latest"]}


def docs():
    for path in [*Path(".").glob("*.md"), *Path("references").glob("*.md")]:
        if path.name in ("AGENTS.md", "npm运营手册.md"):
            continue
        for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding="utf-8")):
            if "://" not in target and not target.startswith("#"):
                if not (path.parent / unquote(target.split("#")[0])).exists():
                    raise ValueError(f"{path} 链接失效 {target}")


def package(core):
    config = json.loads((pack.HERE / "catalog.json").read_bytes())
    pkg = json.loads((pack.HERE / "package.json").read_bytes())
    lock = json.loads((pack.HERE / "package-lock.json").read_bytes())
    version = pkg["version"]
    if not version == lock["version"] == lock["packages"][""]["version"] == config[pack.NAME]["version"]:
        raise ValueError("安装器与清单版本不一致")
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        pack.build(out, config, pkg, include_fonts=False, lock=lock)
        release.verify_archives(out, config[pack.NAME], {}, False)
        path = out / release.tgz(pkg["name"], version)
        subprocess.run([sys.executable, str(pack.HERE / "check.py"), str(path)], check=True)
        smoke.exercise(version, local=path, core=core)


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
    elif sys.argv[1] == "package":
        package("--export" in sys.argv)
    else:
        raise SystemExit("需要 plan 或 package")
