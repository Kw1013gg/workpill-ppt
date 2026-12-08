"""Build the Workpill installer, import ZIP, and optional standalone font package."""
import argparse
import audit
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAME = "workpill-ppt"
FONT_NAME = "@workpill/ppt-fonts"


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def font_inventory(config):
    faces = json.loads((ROOT / config["fontFiles"]).read_text(encoding="utf-8"))["faces"]
    fonts = ROOT / "assets/fonts"
    files = {}
    for name in sorted({face[key] for face in faces for key in ("file", "license")}):
        path = fonts / audit.safe_name(name)
        if not path.is_file() or path.resolve() != path or path.suffix not in (".otf", ".ttf", ".txt"):
            raise ValueError(f"字库文件不安全 {name}")
        files[name] = digest(path)
    for face in faces:
        if files[face["file"]] != face["sha256"]:
            raise ValueError("字库校验失败 " + face["file"])
    return files


def build(out, catalog, package, *, include_fonts=True, lock=None):
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"输出目录非空，请另选目录，已保留 {out}")
    out.mkdir(parents=True, exist_ok=True)
    public = audit.public_files()
    if lock is None:
        lock = json.loads((HERE / "package-lock.json").read_bytes())
    config = catalog[NAME]
    font_files = font_inventory(config)
    npm = shutil.which("npm")
    if not npm:
        raise ValueError("构建需要带 npm 的 Node.js。")
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        cli = stage / "cli"
        skill = cli / "payload" / NAME
        skill.mkdir(parents=True)
        for name in public:
            if name.endswith((".otf", ".ttf")) or name == "README.md":
                continue
            dest = cli / name.removeprefix("installer/") if name.startswith("installer/") else skill / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dest)
        write(cli / "catalog.json", catalog)
        write(cli / "package.json", package)
        ci = [npm, "ci", "--prefer-offline", "--ignore-scripts", "--no-audit", "--no-fund"]
        write(cli / "package-lock.json", lock)
        subprocess.run(ci, cwd=cli, check=True)
        for item in ["README.md", "LICENSE"]:
            shutil.copy2(ROOT / item, cli / item)
        release = {k: config[k] for k in ["version", "fontPackage", "fontVersion"]}
        write(skill / "workpill-release.json", release)
        imports = cli / "imports"
        imports.mkdir()
        files = sorted(f for f in skill.rglob("*") if f.is_file())
        faces = json.loads((skill / config["fontFiles"]).read_bytes())["faces"]
        write(imports / (NAME + ".json"), {
            "files": {f.relative_to(skill).as_posix(): digest(f) for f in files},
            "fonts": {"assets/fonts/" + face["file"]: font_files[face["file"]] for face in faces}
        })
        archive = imports / (NAME + ".zip")
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f.relative_to(skill).as_posix())
        shutil.copy2(archive, out / archive.name)
        packages = [cli]
        if include_fonts:
            fontpkg = stage / "fonts"
            for rel in font_files:
                target = fontpkg / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / "assets/fonts" / rel, target)
            write(fontpkg / "package.json", {
                "name": FONT_NAME, "version": config["fontVersion"], "license": "OFL-1.1",
                "repository": {**package["repository"], "directory": "assets/fonts"},
                "homepage": package["homepage"], "bugs": package["bugs"],
                "description": "Workpill PPT 静态中文字库", "publishConfig": {"access": "public"}
            })
            packages.insert(0, fontpkg)
        for folder in packages:
            subprocess.run([npm, "pack", "--json", "--cache", str(stage / "npm-cache"),
                            "--ignore-scripts", "--pack-destination", str(out)],
                           cwd=folder, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "preview" / "package")
    parser.add_argument("--fonts", action="store_true", help="同时生成独立字库")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(ROOT / "dist") and not out.is_relative_to(ROOT / "dist" / "preview"):
        parser.error("dist 内试包仅可写入 preview 子目录")
    build(out, json.loads((HERE / "catalog.json").read_text(encoding="utf-8")),
          json.loads((HERE / "package.json").read_text(encoding="utf-8")), include_fonts=args.fonts)
    print(out)
