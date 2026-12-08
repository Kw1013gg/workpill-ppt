"""Exercise an actual npx installation in a disposable home and project."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

PRODUCT = "@workpill/skills"
SKILL = "workpill-ppt"
REGISTRY = "https://registry.npmjs.org"


def isolated(root):
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL", "PROCESSOR_ARCHITECTURE",
        "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"}}
    for key, name in {
        "HOME": "home", "USERPROFILE": "home", "APPDATA": "app", "LOCALAPPDATA": "local",
        "XDG_CONFIG_HOME": "config", "XDG_CACHE_HOME": "cache", "WORKPILL_HOME": "store",
        "CODEX_HOME": "codex", "CLAUDE_CONFIG_DIR": "claude", "PI_CODING_AGENT_DIR": "pi",
        "npm_config_cache": "npm-cache", "TMPDIR": "tmp", "TEMP": "tmp", "TMP": "tmp",
        "PLAYWRIGHT_BROWSERS_PATH": "browsers",
    }.items():
        (root / name).mkdir(exist_ok=True)
        env[key] = str(root / name)
    for key in ("userconfig", "globalconfig"):
        config = root / (key + ".npmrc")
        config.touch()
        env["npm_config_" + key] = str(config)
    env.update(npm_config_registry=REGISTRY, npm_config_ignore_scripts="true", npm_config_audit="false",
               npm_config_fund="false", PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def exercise(version, *, local=None, fonts=None, tag=None, previous=None, core=True):
    source = str(local.resolve()) if local else f"{PRODUCT}@{tag or 'latest'}"
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        env = isolated(root)
        project = root / "项目 with spaces"
        project.mkdir()
        if fonts:
            env["WORKPILL_FONT_PACKAGE"] = str(fonts.resolve())
        for key in ("WORKPILL_RUNTIME", "PLAYWRIGHT_BROWSERS_PATH"):
            if os.environ.get(key):
                env[key] = os.environ[key]

        def install(spec, target, *, first):
            cmd = [shutil.which("npx") or "npx", "-y"]
            if local:
                cmd += ["--offline", "--package", spec, "workpill-skills"]
            else:
                cmd.append(spec)
            cmd += ["add", SKILL, "--project", "--json"]
            run_env = {**env, "PI_CODING_AGENT": "1"} if first else env
            result = subprocess.run(cmd, cwd=project, env=run_env, check=True, stdout=subprocess.PIPE)
            row, = json.loads(result.stdout)
            link = Path(row["path"])
            if (link != project / ".agents/skills" / SKILL or not link.resolve().is_relative_to(root)
                    or not (link / "SKILL.md").is_file() or row["version"] != target
                    or json.loads((link / "workpill-release.json").read_bytes())["version"] != target):
                raise ValueError(f"安装目录或版本不符 {target}")
            return link

        if previous:
            install(f"{PRODUCT}@{previous}", previous, first=True)
        link = install(source, version, first=not previous)
        if core:
            html = project / "sample.html"
            output = project / "sample.pptx"
            html.write_text('''<!doctype html><meta charset="utf-8"><style>
                body {margin:0;width:1280px;height:720px;font-family:"Noto Sans SC"}
                p {margin:0;padding:80px;font-size:42px}</style><p>季度报告校样</p>''', encoding="utf-8")
            subprocess.run(["node", str(link / "scripts/workpill.mjs"), "export", "pptx",
                            str(html), "--sample", "-o", str(output)], cwd=project, env=env, check=True)
            with ZipFile(output) as z:
                slide = ET.fromstring(z.read("ppt/slides/slide1.xml"))
                if ("季度报告校样" not in "".join(t.text or "" for t in slide.findall(".//{*}t"))
                        or not any(n.startswith("ppt/fonts/") for n in z.namelist())):
                    raise ValueError("未找到可编辑中文或嵌入字体")
        print(f"通过 npx {version} {'升级' if previous else '首次安装'}" + ("、可编辑文字与嵌字" if core else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--fonts", type=Path)
    parser.add_argument("--install-only", action="store_true")
    args = parser.parse_args()
    import tarfile
    with tarfile.open(args.package) as archive:
        version = json.load(archive.extractfile("package/package.json"))["version"]
    exercise(version, local=args.package, fonts=args.fonts, core=not args.install_only)
