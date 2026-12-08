"""Validate the public file boundary before copying and after npm pack."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_FILES = ["SKILL.md", "参考库.html", "package.json", "LICENSE", "README.md",
                 "scripts", "agents", "assets", "references", "installer/bin", "installer/lib"]
BUILD_FILES = ["installer/package.json", "installer/package-lock.json", "installer/catalog.json",
               "installer/pack.py", "installer/audit.py", "installer/release.py",
               "installer/check.py", "installer/smoke.py", "CHANGELOG.md"]
SECRET = re.compile(rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?:npm_|gh[pousr]_)[A-Za-z0-9]{30,}|"
                    rb"sk-[A-Za-z0-9_-]{24,}|(?:/Users/|/home/|[A-Z]:\\Users\\)[^/\\\s]+[/\\]")
TEXT = {".js", ".cjs", ".mjs", ".py", ".md", ".json", ".css", ".html", ".tsv", ".yaml", ".txt", ""}


def safe_name(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or str(path) != name or "\\" in name or ":" in name
            or ".." in path.parts or any(ord(c) < 32 for c in name)):
        raise ValueError(f"不安全的归档路径 {name}")
    return path


def public_files():
    # Only reviewed Git files enter recursive resource directories. Reject symlink ancestors too.
    raw = subprocess.check_output(["git", "ls-files", "-z", "--", *PRODUCT_FILES], cwd=ROOT)
    names = sorted(raw.decode().rstrip("\0").split("\0"))
    extra = subprocess.check_output(["git", "ls-files", "-z", "--others", "--exclude-standard",
                                     "--", *PRODUCT_FILES], cwd=ROOT)
    if extra:
        raise ValueError("存在未列入 Git 清单的产品文件，请先核对公开范围")
    for name in names:
        p = ROOT / safe_name(name)
        if not p.is_file() or p.is_symlink():
            raise ValueError(f"缺失文件或符号链接 {name}")
        if any((ROOT / x).is_symlink() for x in p.relative_to(ROOT).parents):
            raise ValueError(f"禁止通过目录链接打包 {name}")
        if (any(part.startswith(".") for part in Path(name).parts)
                or p.suffix.lower() not in TEXT | {".otf", ".ttf", ".whl", ".jpg", ".png"}
                or (p.suffix.lower() in TEXT and SECRET.search(p.read_bytes()))):
            raise ValueError(f"请核对非公开文件、凭据或私人路径 {name}")
    return names


def snapshot(updates=None):
    updates = updates or {}
    return {n: hashlib.sha256(updates[n] if n in updates else (ROOT / n).read_bytes()).hexdigest()
            for n in sorted(public_files() + BUILD_FILES)}


def members(archive):
    names = set()
    for item in archive:
        path = safe_name(item.name)
        if not item.isfile() or path.parts[0] != "package" or item.name in names:
            raise ValueError(f"非法、重复或链接归档项 {item.name}")
        names.add(item.name)
    return names


def audit_package(path, zip_path, skill, lock):
    public = public_files()
    expected = {n for n in public if n != "README.md" and not n.startswith("installer/")
                and not n.endswith((".ttf", ".otf"))} | {"workpill-release.json"}
    cli = {n.removeprefix("installer/") for n in public if n.startswith("installer/")}
    roots = cli | {"README.md", "LICENSE", "catalog.json", "package.json",
                   f"imports/{skill}.json", f"imports/{skill}.zip"}
    prefix = f"package/payload/{skill}/"
    with tarfile.open(path) as archive, ZipFile(zip_path) as z:
        names = members(archive)
        bundled = {n for n in names if n.startswith("package/node_modules/")}
        allowed = [f"package/{p}/" for p in lock["packages"] if p.startswith("node_modules/")]
        if any(not any(n.startswith(a) for a in allowed) for n in bundled):
            raise ValueError("安装包中含未锁定的依赖")
        def read(n):
            return archive.extractfile(n).read()
        for p, dep in lock["packages"].items():
            if p and not dep.get("optional") and json.loads(read(f"package/{p}/package.json"))["version"] != dep["version"]:
                raise ValueError(f"依赖与锁文件不符 {p}")
        if names - bundled != {"package/" + n for n in roots} | {prefix + n for n in expected}:
            raise ValueError("安装包清单与公开文件范围不符")
        if not archive.getmember("package/bin/workpill-skills.mjs").mode & 0o111:
            raise ValueError("CLI 不可执行")
        for n in cli | {"README.md", "LICENSE"}:
            source = ROOT / ("installer" if n in cli else "") / n
            if read("package/" + n) != source.read_bytes():
                raise ValueError(f"安装器文件与源码不符 {n}")
        manifest = json.loads(read(f"package/imports/{skill}.json"))["files"]
        if set(manifest) != expected or set(z.namelist()) != expected or len(z.infolist()) != len(expected):
            raise ValueError("ZIP 与安装清单不一致")
        for item in z.infolist():
            n = item.filename
            safe_name(n)
            raw = z.read(item)
            if (stat.S_ISLNK(item.external_attr >> 16) or raw != read(prefix + n)
                    or hashlib.sha256(raw).hexdigest() != manifest[n]
                    or (n != "workpill-release.json" and raw != (ROOT / n).read_bytes())):
                raise ValueError(f"ZIP、安装包或源码内容不符 {n}")
