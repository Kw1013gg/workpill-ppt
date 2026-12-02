"""准备 Workpill PPT 的稳定版本，或交互确认发布已经验证的产物。"""
import argparse
import base64
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZipFile

import pack

ROOT = pack.ROOT
DIST = ROOT / "dist"
REGISTRY = "https://registry.npmjs.org"
PRODUCT = "@workpill/skills"
LEVELS = ("patch", "minor", "major")
SOURCES = ("installer/package.json", "installer/package-lock.json", "installer/catalog.json", "CHANGELOG.md")


def numbers(version):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        raise ValueError(f"需要 x.y.z 格式的稳定版本号，收到 {version!r}")
    return tuple(map(int, version.split(".")))


def bump(version, level):
    major, minor, patch = numbers(version)
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def tgz(name, version):
    return f"{name.removeprefix('@').replace('/', '-')}-{version}.tgz"


def integrity(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha512()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return "sha512-" + base64.b64encode(checksum.digest()).decode()


def npm(*args, cwd=ROOT):
    subprocess.run([shutil.which("npm") or "npm", *args], cwd=cwd, check=True)


def previous_package(version, temp):
    filename = tgz(PRODUCT, version)
    for path in (DIST / f"v{version}" / filename, DIST / filename):
        if path.is_file():
            return path
    print(f"取得上一版 {PRODUCT}@{version} 以验证真实升级。", flush=True)
    npm("pack", f"{PRODUCT}@{version}", "--ignore-scripts", "--registry", REGISTRY,
        "--pack-destination", str(temp), cwd=temp)
    return temp / filename


def archive_json(archive, name):
    with archive.extractfile("package/" + name) as member:
        return json.load(member)


def previous_fonts(previous, current):
    with tarfile.open(previous) as archive:
        old = archive_json(archive, "catalog.json")[pack.NAME]
        pkg = archive_json(archive, "package.json")
        if ((pkg["name"], pkg["version"]) != (PRODUCT, current["version"]) or
                old["version"] != current["version"] or old["fontPackage"] != current["fontPackage"] or
                old["fontVersion"] != current["fontVersion"]):
            raise ValueError("上一版安装器与仓库的版本记录不一致，请检查版本基线。")
        manifest = archive_json(archive, f"imports/{pack.NAME}.json")
        faces = archive_json(archive, f"payload/{pack.NAME}/" + old["fontFiles"])["faces"]
    files = {f["file"]: manifest["fonts"]["assets/fonts/" + f["file"]] for f in faces}
    files.update({f["license"]: manifest["files"]["assets/fonts/" + f["license"]] for f in faces})
    return files


def check_font_archive(path, version, files):
    with tarfile.open(path) as archive:
        pkg = archive_json(archive, "package.json")
        if (pkg["name"], pkg["version"], pkg["license"]) != (pack.FONT_NAME, version, "OFL-1.1"):
            raise ValueError("字体包元数据不匹配。")
        for rel, checksum in files.items():
            if hashlib.sha256(archive.extractfile("package/" + rel).read()).hexdigest() != checksum:
                raise ValueError(f"字体包内容不匹配 {rel}")


def changelog(text, version):
    marker = "## 待发布"
    if len(re.findall(r"^## 待发布$", text, re.M)) != 1:
        raise ValueError("CHANGELOG.md 需要一个「## 待发布」标题。")
    if re.search(rf"^## {re.escape(version)}(?:\s|$)", text, re.M):
        raise ValueError(f"CHANGELOG.md 已包含 {version}。")
    return re.sub(r"^## 待发布$", f"{marker}\n\n## {version} · {date.today().isoformat()}",
                  text, count=1, flags=re.M)


def verify_archives(out, config, font_files, new_fonts):
    version = config["version"]
    installer = out / tgz(PRODUCT, version)
    zip_path = out / (pack.NAME + ".zip")
    license_text = (ROOT / "LICENSE").read_bytes()
    upstream_notice = "assets/deck-specimens/HUASHU-DESIGN-LICENSE.txt"
    with tarfile.open(installer) as archive, ZipFile(zip_path) as zipped:
        skill_notice = archive.extractfile(f"package/payload/{pack.NAME}/{upstream_notice}").read()
        if not skill_notice == zipped.read(upstream_notice) == (ROOT / upstream_notice).read_bytes():
            raise ValueError("安装器或 ZIP 中的 huashu-design 许可证与源码不一致。")
        pkg = archive_json(archive, "package.json")
        release = archive_json(archive, f"payload/{pack.NAME}/workpill-release.json")
        expected = {k: config[k] for k in ("version", "fontVersion", "fontPackage")}
        if not (pkg["name"] == PRODUCT and pkg["version"] == version and pkg["license"] == "MIT"
                and archive_json(archive, "catalog.json")[pack.NAME] == config and release == expected
                and json.loads(zipped.read("workpill-release.json")) == expected
                and archive.extractfile("package/LICENSE").read() == zipped.read("LICENSE") == license_text
                and archive.extractfile(f"package/payload/{pack.NAME}/LICENSE").read() == license_text
                and archive.extractfile(f"package/imports/{pack.NAME}.zip").read() == zip_path.read_bytes()):
            raise ValueError("安装器、Skill 与 ZIP 的版本、许可证或内容不一致。")
    hashes = {installer.name: integrity(installer), zip_path.name: pack.digest(zip_path)}
    if new_fonts:
        fonts = out / tgz(pack.FONT_NAME, config["fontVersion"])
        check_font_archive(fonts, config["fontVersion"], font_files)
        hashes[fonts.name] = integrity(fonts)
    return hashes


@contextmanager
def release_lock():
    DIST.mkdir(exist_ok=True)
    with (DIST / ".release.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("另一个发布任务正在运行。") from exc
        yield


def finish_preparation(ready):
    receipt = json.loads((ready / "release.json").read_bytes())
    version = receipt["version"]
    numbers(version)
    dest = DIST / f"v{version}"
    if dest.exists():
        raise ValueError(f"版本目录已存在，请先核对 {dest}")
    changes = json.loads((ready / "source-updates.json").read_bytes())
    for name in SOURCES:
        before, after = changes[name]
        if (ROOT / name).read_bytes() not in (before.encode(), after.encode()):
            raise ValueError(f"{name} 在验证期间有改动。已保留 {ready} 中的候选产物与原始记录。")
    for name in SOURCES:
        path = ROOT / name
        after = changes[name][1].encode()
        if path.read_bytes() != after:
            with TemporaryDirectory(dir=path.parent) as tmp:
                staged = Path(tmp) / path.name
                staged.write_bytes(after)
                shutil.copymode(path, staged)
                staged.replace(path)
    ready.rename(dest)
    print(f"已验证 {version}，产物在 {dest}\n确认发布时运行 python3 installer/release.py publish {version}")
    return version


def prepare(level, font_level):
    ready = DIST / ".release-ready"
    if ready.exists():
        return finish_preparation(ready)
    original = {p: (ROOT / p).read_bytes().decode() for p in SOURCES}
    pkg, lock, catalog = (json.loads(original[name]) for name in SOURCES[:3])
    config = catalog[pack.NAME]
    old, old_font = config["version"], config["fontVersion"]
    if not (old == pkg["version"] == lock["version"] == lock["packages"][""]["version"]
            and config["fontPackage"] == f"{pack.FONT_NAME}@{old_font}"):
        raise ValueError("安装器、锁文件与 Skill 清单版本不一致。")
    version = bump(old, level)
    if (DIST / f"v{version}").exists():
        raise ValueError(f"dist/v{version} 已存在，请检查已有发布文件。")
    with TemporaryDirectory(dir=DIST) as tmp:
        temp = Path(tmp)
        previous = previous_package(old, temp)
        font_files = pack.font_inventory(config)
        changed = previous_fonts(previous, config) != font_files
        new_fonts = changed or font_level is not None
        if new_fonts:
            config["fontVersion"] = bump(old_font, font_level or "patch")
            config["fontPackage"] = f"{pack.FONT_NAME}@{config['fontVersion']}"
        config["version"] = pkg["version"] = lock["version"] = lock["packages"][""]["version"] = version
        notes = changelog(original["CHANGELOG.md"], version)
        output = temp / "artifacts"
        print(f"准备 {old} → {version}，字体 {config['fontVersion']}" +
              ("（新包）" if new_fonts else "（复用）"), flush=True)
        pack.build(output, catalog, pkg, include_fonts=new_fonts, lock=lock)
        hashes = verify_archives(output, config, font_files, new_fonts)
        subprocess.run([sys.executable, str(pack.HERE / "check.py"), str(output / tgz(PRODUCT, version)),
                        "--previous", str(previous)], check=True, env={**os.environ, "PYTHONOPTIMIZE": "0"})
        receipt = {"version": version, "previous": old, "fontVersion": config["fontVersion"],
                   "previousFont": old_font, "newFonts": new_fonts, "files": hashes}
        pack.write(output / "release.json", receipt)
        updated = [json.dumps(value, ensure_ascii=False, indent=2) + "\n" for value in (pkg, lock, catalog)] + [notes]
        pack.write(output / "source-updates.json", {n: [original[n], s] for n, s in zip(SOURCES, updated)})
        output.rename(ready)
    return finish_preparation(ready)


def registry(name):
    with urlopen(REGISTRY + "/" + quote(name, safe="@"), timeout=30) as response:
        return json.load(response)


def remote_hash(info, version):
    if version not in info["versions"]:
        return None
    return info["versions"][version]["dist"]["integrity"]


def smoke_registry(previous, version):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "project"
        project.mkdir()
        env = {**os.environ, "WORKPILL_HOME": str(root / "store")}
        for command, target in [("add", previous), ("update", version)]:
            args = [shutil.which("npm") or "npm", "exec", "--yes", "--registry", REGISTRY,
                    "--cache", str(root / "npm-cache"), "--package", f"{PRODUCT}@{target}", "--",
                    "workpill-skills", command, pack.NAME, "--agent", "pi", "--project", "--json"]
            result = subprocess.run(args, cwd=project, env=env, check=True, stdout=subprocess.PIPE)
            row, = json.loads(result.stdout)
            installed = json.loads((Path(row["path"]) / "workpill-release.json").read_bytes())
            if row["version"] != target or installed["version"] != target:
                raise ValueError(f"npm 实装版本与 {target} 不一致。")


def publish(version):
    numbers(version)
    folder = DIST / f"v{version}"
    if not (folder / "release.json").is_file():
        raise ValueError(f"缺少已验证的发布清单 {folder / 'release.json'}")
    release = json.loads((folder / "release.json").read_bytes())
    if release["version"] != version:
        raise ValueError("发布清单的版本不一致。")
    font = release["fontVersion"]
    numbers(font)
    packages = [(PRODUCT, version)]
    if release["newFonts"]:
        packages.insert(0, (pack.FONT_NAME, font))
    zip_name = pack.NAME + ".zip"
    hashes = release["files"]
    artifacts = {name: folder / tgz(name, target) for name, target in packages}
    if pack.digest(folder / zip_name) != hashes[zip_name]:
        raise ValueError("WorkBuddy ZIP 的摘要已改变。")
    for name, target in packages:
        file = artifacts[name]
        if integrity(file) != hashes[file.name]:
            raise ValueError(f"已验证的产物发生变化 {file}")
    print("将发布到 " + REGISTRY + " 并更新 latest：" +
          "、".join(f"{name}@{target}" for name, target in packages), flush=True)
    if not release["newFonts"]:
        print(f"复用字体 {font}。若该字体尚未上线，将先补发先前已验证的字体包。")
    if not sys.stdin.isatty() or input(f"输入完整版本号 {version} 确认，直接回车取消：").strip() != version:
        print("已取消，产物保留。")
        return
    if not release["newFonts"] and not remote_hash(registry(pack.FONT_NAME), font):
        filename = tgz(pack.FONT_NAME, font)
        installer = artifacts[PRODUCT]
        with tarfile.open(installer) as archive:
            config = archive_json(archive, "catalog.json")[pack.NAME]
        files = previous_fonts(installer, config)
        for candidate in sorted(DIST.glob(f"v*/{filename}")):
            saved = json.loads((candidate.parent / "release.json").read_bytes())
            checksum = integrity(candidate)
            if saved["files"].get(filename) == checksum:
                check_font_archive(candidate, font, files)
                artifacts[pack.FONT_NAME] = candidate
                hashes[filename] = checksum
                packages.insert(0, (pack.FONT_NAME, font))
                break
        else:
            raise ValueError(f"npm 缺少 {filename}，请恢复保存该字体包和 release.json 的版本目录。")
    # Check both packages before the first mutation, including retries of partial publication.
    stable = {}
    def check_remote(name, target):
        info = registry(name)
        latest = info["dist-tags"].get("latest")
        actual = remote_hash(info, target)
        if not latest or numbers(latest) > numbers(target):
            raise ValueError(f"{name} 当前 latest 为 {latest}，请核对发布顺序。")
        if latest not in (stable.setdefault(name, latest), target):
            raise ValueError(f"{name} 的 latest 在发布期间改变，请重新核对。")
        if actual is not None and actual != hashes[tgz(name, target)]:
            raise ValueError(f"{name}@{target} 已被其他内容占用。")
        return actual, latest
    for item in packages:
        check_remote(*item)
    for name, target in packages:
        actual, latest = check_remote(name, target)
        if actual is None:
            if integrity(artifacts[name]) != hashes[tgz(name, target)]:
                raise ValueError(f"发布前发现产物摘要改变 {artifacts[name]}")
            npm("publish", str(artifacts[name]), "--registry", REGISTRY, "--access", "public",
                "--tag", "candidate", "--ignore-scripts")
            actual, latest = check_remote(name, target)
        if actual != hashes[tgz(name, target)]:
            raise ValueError(f"npm 尚未返回 {name}@{target} 的匹配摘要，可重试同一条发布命令。")
        if latest != target:
            if name == PRODUCT:
                smoke_registry(latest, target)
                check_remote(name, target)
            npm("dist-tag", "add", f"{name}@{target}", "latest", "--registry", REGISTRY)
            if check_remote(name, target)[1] != target:
                raise ValueError(f"请重试并核对 {name} 的 latest。")
    print(f"npm 已确认 {PRODUCT}@{version}，latest 与本次产物一致。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    for level in LEVELS:
        sub = commands.add_parser(level, help=f"准备 {level} 版本")
        sub.add_argument("--fonts", choices=LEVELS, help="显式指定独立字体包的升级幅度")
    commands.add_parser("publish", help="确认并发布已验证版本").add_argument("version")
    args = parser.parse_args()
    action = args.action
    if action is None:
        if not sys.stdin.isatty():
            parser.error("请选择 patch、minor 或 major")
        action = input("选择升级幅度（patch / minor / major）：").strip()
        if action not in LEVELS:
            parser.error("请选择 patch、minor 或 major")
    with release_lock():
        if action == "publish":
            publish(args.version)
        else:
            version = prepare(action, getattr(args, "fonts", None))
            if sys.stdin.isatty():
                publish(version)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, EOFError, subprocess.CalledProcessError, tarfile.TarError) as error:
        sys.exit(f"发布流程停止：{error}")
