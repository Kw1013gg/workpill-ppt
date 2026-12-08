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

import audit
import pack
import smoke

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
        if audit.members(archive) != {"package/" + n for n in [*files, "package.json"]}:
            raise ValueError("字体包公开清单不符")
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
    lock = json.loads((pack.HERE / "package-lock.json").read_bytes())
    audit.audit_package(installer, zip_path, pack.NAME, lock)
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
    if audit.snapshot({n: changes[n][1].encode() for n in SOURCES}) != receipt["inputs"]:
        raise ValueError("准备过程中打包输入已变化，请核对保留的候选目录。")
    check_files(ready, receipt)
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
    print(f"已验证 {version}，产物在 {dest}\n请先核对候选并提交推送，等待对应 CI 通过。")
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
        updated = [json.dumps(value, ensure_ascii=False, indent=2) + "\n" for value in (pkg, lock, catalog)] + [notes]
        inputs = audit.snapshot({n: s.encode() for n, s in zip(SOURCES, updated)})
        pack.build(output, catalog, pkg, include_fonts=new_fonts, lock=lock)
        hashes = verify_archives(output, config, font_files, new_fonts)
        subprocess.run([sys.executable, str(pack.HERE / "check.py"), str(output / tgz(PRODUCT, version)),
                        "--previous", str(previous)], check=True, env={**os.environ, "PYTHONOPTIMIZE": "0"})
        sha256 = {name: pack.digest(output / name) for name in hashes}
        (output / "SHA256SUMS").write_text(sums(sha256), encoding="utf-8", newline="\n")
        receipt = {"version": version, "previous": old, "fontVersion": config["fontVersion"],
                   "inputs": inputs, "sha256": sha256, "checks": ["archives", "lifecycle", "upgrade", "rollback"],
                   "base": git("rev-parse", "HEAD"), "python": sys.version.split()[0],
                   "node": tool_version("node"), "npm": tool_version("npm"),
                   "previousFont": old_font, "newFonts": new_fonts, "files": hashes}
        pack.write(output / "release.json", receipt)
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


def tool_version(name):
    return subprocess.check_output([shutil.which(name) or name, "--version"], text=True).strip()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def sums(digests):
    return "".join(f"{value}  {name}\n" for name, value in sorted(digests.items()))


def packages(receipt):
    if receipt["newFonts"]:
        yield pack.FONT_NAME, receipt["fontVersion"], receipt["previousFont"]
    yield PRODUCT, receipt["version"], receipt["previous"]


def check_files(folder, receipt):
    required = {tgz(name, target) for name, target, _ in packages(receipt)} | {pack.NAME + ".zip"}
    if required != set(receipt["files"]) or required != set(receipt["sha256"]):
        raise ValueError("交付清单不完整")
    for filename in required:
        path = folder / filename
        if (path.is_symlink() or pack.digest(path) != receipt["sha256"][filename]
                or (filename.endswith(".tgz") and integrity(path) != receipt["files"][filename])):
            raise ValueError(f"已验收文件发生变化 {filename}")
    if (folder / "SHA256SUMS").read_text() != sums(receipt["sha256"]):
        raise ValueError("校验清单已变化")


def candidate(version):
    numbers(version)
    folder = DIST / f"v{version}"
    receipt = json.loads((folder / "release.json").read_bytes())
    if receipt["version"] != version:
        raise ValueError("发布清单版本不符")
    for field in ("previous", "fontVersion", "previousFont"):
        numbers(receipt[field])
    check_files(folder, receipt)
    # A fix to the smoke runner can be revalidated against the exact same bytes.
    current = audit.snapshot()
    changed = {n for n in current.keys() | receipt["inputs"].keys()
               if current.get(n) != receipt["inputs"].get(n)}
    if changed - {"installer/smoke.py", "installer/release.py"}:
        raise ValueError("构建输入与已验收源码不一致")
    receipt["validationTools"] = {n: current[n] for n in changed}
    return folder, receipt


def github(path):
    return json.loads(subprocess.check_output([
        "curl", "-q", "-fsS", "--max-time", "30",
        "https://api.github.com/repos/Kw1013gg/workpill-ppt/" + path]))


def verified_commit(receipt):
    sha = git("rev-parse", "HEAD")
    if git("diff", "--name-only", "HEAD", "--", *audit.PRODUCT_FILES, *audit.BUILD_FILES):
        raise ValueError("打包输入与 HEAD 不一致")
    tree = set(git("ls-tree", "-r", "--name-only", "-z", "HEAD", "--", *audit.PRODUCT_FILES,
                   *audit.BUILD_FILES).strip("\0").split("\0"))
    if tree != set(receipt["inputs"]):
        raise ValueError("提交中缺少发布输入，或文件范围已改变")
    if github("commits/main")["sha"] != sha:
        raise ValueError("远端 main 与本地 HEAD 不一致")
    runs = github(f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}")["workflow_runs"]
    if not runs or runs[0]["head_sha"] != sha or runs[0]["conclusion"] != "success":
        raise ValueError(f"等待 {sha} 对应的 push CI 通过")
    return sha


def remote_state(name, target, previous, digest):
    info = registry(name)
    stable = info["dist-tags"].get("latest")
    if stable not in (previous, target):
        raise ValueError(f"{name} 的 latest 已变为 {stable}，请核对发布顺序")
    actual = remote_hash(info, target)
    if actual is not None and actual != digest:
        raise ValueError(f"{name}@{target} 已被其他内容占用")
    if info["dist-tags"].get("next") not in (None, previous, target):
        raise ValueError(f"{name} 的 next 已指向其他候选，请先核对")
    return actual, info["dist-tags"]


def confirm(action, version):
    if not sys.stdin.isatty() or input(f"{action}，输入 {version} 确认，回车取消：").strip() != version:
        raise ValueError("已取消，未执行本阶段写入")


def verify_download(path, tag):
    # The maintainer's independent checker uses anonymous HTTPS and the exact registry URL.
    checker = Path.home() / ".codex/skills/open-source-skill-release/scripts/verify_npm.py"
    if not checker.is_file():
        raise ValueError("维护端缺少 open-source-skill-release/scripts/verify_npm.py")
    subprocess.run([sys.executable, str(checker), str(path), "--tag", tag], check=True)


def record(path, data):
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        pack.write(staged, data)
        staged.replace(path)


def local_test(version):
    folder, r = candidate(version)
    filename = tgz(pack.FONT_NAME, r["fontVersion"])
    fonts = folder / filename if r["newFonts"] else DIST / ("v" + r["fontVersion"]) / filename
    if not fonts.is_file():
        fonts = next(DIST.glob(f"v*/{filename}"), None)
    if fonts:
        check_font_archive(fonts, r["fontVersion"], pack.font_inventory(json.loads((pack.HERE / "catalog.json").read_bytes())[pack.NAME]))
    smoke.exercise(version, local=folder / tgz(PRODUCT, version), fonts=fonts)
    check_files(folder, r)
    if candidate(version)[1]["validationTools"] != r["validationTools"]:
        raise ValueError("验收脚本在检查期间发生变化")
    record(folder / "local.json", {"sha256": r["sha256"], "validationTools": r["validationTools"],
                                   "checks": ["npx", "editable-pptx", "embedded-fonts"]})


def publish(version, action):
    folder, r = candidate(version)
    local = json.loads((folder / "local.json").read_bytes())
    if local["sha256"] != r["sha256"] or local.get("validationTools", {}) != r["validationTools"]:
        raise ValueError("需要先验证同一候选的本地安装与 PPT 导出")
    sha = verified_commit(r)
    evidence = {"commit": sha, "sha256": r["sha256"]}
    binding = folder / "commit.json"
    if binding.exists() and json.loads(binding.read_bytes()) != evidence:
        raise ValueError("候选已绑定另一提交，请核查")
    record(binding, evidence)
    if not r["newFonts"] and not remote_hash(registry(pack.FONT_NAME), r["fontVersion"]):
        raise ValueError("所需字体版本未上线，请单独核查，未自动补发")

    def state(name, target, previous):
        return remote_state(name, target, previous, r["files"][tgz(name, target)])

    items = list(packages(r))
    for item in items:
        state(*item)
    if action == "next":
        confirm("公开发布至 npm next，保留 latest", version)
        for name, target, previous in items:
            path = folder / tgz(name, target)
            actual, tags = state(name, target, previous)
            if actual is None:
                args = ("publish", str(path), "--registry", REGISTRY, "--access", "public",
                        "--tag", "next", "--ignore-scripts")
                npm(*args, "--dry-run")
                check_files(folder, r)
                npm(*args)
            elif tags.get("next") != target:
                raise ValueError("同版已存在但 next 不匹配，请核对标签，未重复发布")
            actual, tags = state(name, target, previous)
            if not actual or tags.get("next") != target:
                raise ValueError("请等待 npm 同步后复核 next")
        print("已公开候选，请运行 verify-next。")
        return
    if action == "promote":
        if json.loads((folder / "verify-next.json").read_bytes()) != evidence:
            raise ValueError("请先完成同一提交的 next 验证")
        confirm("确认候选验收完成，将同一版本设为 latest", version)
        for name, target, previous in items:
            actual, tags = state(name, target, previous)
            if not actual or tags.get("next") != target:
                raise ValueError("next 已改变，停止切换")
            if tags.get("latest") != target:
                npm("dist-tag", "add", f"{name}@{target}", "latest", "--registry", REGISTRY)
                if state(name, target, previous)[1].get("latest") != target:
                    raise ValueError("请等待 npm 同步后复核 latest")
        print("已切换，请运行 verify-latest。")
        return
    tag = {"verify-next": "next", "verify-latest": "latest"}[action]
    for name, target, previous in items:
        verify_download(folder / tgz(name, target), tag)
    smoke.exercise(version, tag="next" if tag == "next" else None)
    if tag == "next":
        smoke.exercise(version, tag="next", previous=r["previous"], core=False)
    for item in items:
        if state(*item)[1].get(tag) != item[1]:
            raise ValueError(f"安装期间 {tag} 发生变化")
    check_files(folder, r)
    record(folder / (action + ".json"), evidence)
    print(f"{tag} 验证完成，提交 {sha}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    for level in LEVELS:
        commands.add_parser(level, help=f"只在本地准备 {level}").add_argument("--fonts", choices=LEVELS)
    for action in ("local", "next", "verify-next", "promote", "verify-latest"):
        commands.add_parser(action).add_argument("version")
    args = parser.parse_args()
    if args.action is None:
        if not sys.stdin.isatty():
            parser.error("请选择 patch、minor、major 或指定验证阶段")
        args.action = input("仅准备本地版本（patch / minor / major）：").strip()
        if args.action not in LEVELS:
            parser.error("请选择 patch、minor 或 major")
        args.fonts = None
    with release_lock():
        if args.action in LEVELS:
            prepare(args.action, args.fonts)
        elif args.action == "local":
            local_test(args.version)
        else:
            publish(args.version, args.action)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, EOFError, subprocess.CalledProcessError, tarfile.TarError) as error:
        sys.exit(f"发布流程停止：{error}")
