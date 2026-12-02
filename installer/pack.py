"""Build the Workpill installer, import ZIP, and optional standalone font package."""
import argparse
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
    files = {name: digest(fonts / name) for name in
             sorted({face[key] for face in faces for key in ("file", "license")})}
    for face in faces:
        if files[face["file"]] != face["sha256"]:
            raise ValueError("字库校验失败 " + face["file"])
    return files


def build(out, catalog, package, *, include_fonts=True, lock=None):
    out.mkdir(parents=True, exist_ok=True)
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
        for item in ["bin", "lib"]:
            shutil.copytree(HERE / item, cli / item)
        write(cli / "catalog.json", catalog)
        write(cli / "package.json", package)
        ci = [npm, "ci", "--prefer-offline", "--ignore-scripts", "--no-audit", "--no-fund"]
        if lock is not None:
            write(cli / "package-lock.json", lock)
            subprocess.run(ci, cwd=cli, check=True)
        else:
            if not (HERE / "node_modules/skills/package.json").is_file():
                subprocess.run(ci, cwd=HERE, check=True)
            shutil.copytree(HERE / "node_modules", cli / "node_modules", symlinks=True)
        for item in ["README.md", "LICENSE"]:
            shutil.copy2(ROOT / item, cli / item)
        for item in ["SKILL.md", "参考库.html", "package.json", "LICENSE"]:
            shutil.copy2(ROOT / item, skill / item)
        ignore = shutil.ignore_patterns(".DS_Store", "__pycache__", "*.pyc", "*.otf", "*.ttf")
        for item in ["scripts", "agents", "assets", "references"]:
            shutil.copytree(ROOT / item, skill / item, ignore=ignore)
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
                "description": "Workpill PPT 静态中文字库", "publishConfig": {"access": "public"}
            })
            packages.insert(0, fontpkg)
        for folder in packages:
            subprocess.run([npm, "pack", "--json", "--cache", str(stage / "npm-cache"),
                            "--ignore-scripts", "--pack-destination", str(out)],
                           cwd=folder, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    out = parser.parse_args().out.resolve()
    build(out, json.loads((HERE / "catalog.json").read_text(encoding="utf-8")),
          json.loads((HERE / "package.json").read_text(encoding="utf-8")))
    print(out)
