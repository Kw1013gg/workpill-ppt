"""Build both registry tarballs and the WorkBuddy import package from the skill checkout."""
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

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    npm = shutil.which("npm")
    config = json.loads((HERE / "catalog.json").read_text())[NAME]
    if not (HERE / "node_modules/skills/package.json").is_file():
        subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HERE, check=True)
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        cli = stage / "cli"
        skill = cli / "payload" / NAME
        skill.mkdir(parents=True)
        for item in ["bin", "lib", "node_modules"]:
            shutil.copytree(HERE / item, cli / item, symlinks=True)
        for item in ["catalog.json", "package.json"]:
            shutil.copy2(HERE / item, cli / item)
        shutil.copy2(ROOT / "README.md", cli / "README.md")
        for item in ["SKILL.md", "参考库.html", "package.json"]:
            shutil.copy2(ROOT / item, skill / item)
        ignore = shutil.ignore_patterns(".DS_Store", "__pycache__", "*.pyc", "*.otf", "*.ttf")
        for item in ["scripts", "agents", "assets", "references"]:
            shutil.copytree(ROOT / item, skill / item, ignore=ignore)
        write(skill / "workpill-release.json", {k:config[k] for k in ["version","fontPackage","fontVersion"]})
        imports = cli / "imports"
        imports.mkdir()
        files = sorted(f for f in skill.rglob("*") if f.is_file())
        faces = json.loads((skill / config["fontFiles"]).read_text())["faces"]
        fontpkg = stage / "fonts"
        fontpkg.mkdir()
        for f in faces:
            source = ROOT / "assets/fonts" / f["file"]
            if digest(source) != f["sha256"]:
                raise ValueError("字库校验失败 " + str(source))
            for rel in [f["file"],f["license"]]:
                target = fontpkg / rel
                if not target.exists():
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(ROOT / "assets/fonts" / rel,target)
        write(fontpkg / "package.json", {"name":"@workpill/ppt-fonts","version":config["fontVersion"],"license":"OFL-1.1","description":"Workpill PPT 静态中文字库","publishConfig":{"access":"public"}})
        write(imports / (NAME+".json"), {"files":{f.relative_to(skill).as_posix():digest(f) for f in files},
            "fonts":{"assets/fonts/"+f["file"]:f["sha256"] for f in faces}})
        archive = imports / (NAME+".zip")
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f.relative_to(skill).as_posix())
        shutil.copy2(archive, out / archive.name)
        for package in [fontpkg, cli]:
            subprocess.run([npm,"pack","--json","--cache",str(stage / "npm-cache"),"--ignore-scripts","--pack-destination",str(out)],cwd=package,check=True,stdout=subprocess.DEVNULL)
        print(out)
if __name__ == "__main__":
    main()
