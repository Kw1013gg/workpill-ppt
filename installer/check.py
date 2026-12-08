"""Run lifecycle checks against a built npm tarball in a disposable project."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from smoke import isolated
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

def main():
    if not __debug__:
        raise SystemExit("验收不可禁用断言")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tarball", type=Path)
    parser.add_argument("--previous", type=Path, help="用上一版 tgz 实测安装、升级和切回")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "项目 with spaces"
        project.mkdir()
        with tarfile.open(args.tarball.resolve()) as archive:
            archive.extractall(root, filter="data")
        package = root / "package"
        skill = "workpill-ppt"
        env = isolated(root)
        def run(*args, code=0, host=None, json_output=True, cli=package):
            cmd = ["node",str(cli/"bin/workpill-skills.mjs"),*args]
            if json_output:
                cmd.append("--json")
            result = subprocess.run(cmd, cwd=project, env={**env, **(host or {})}, capture_output=True,
                                    stdin=subprocess.DEVNULL, encoding="utf-8")
            assert result.returncode == code, (cmd,result.returncode,result.stdout,result.stderr)
            if json_output and result.stdout:
                return json.loads(result.stdout)
            return (result.stdout + result.stderr).strip()
        run("add",skill,"--project",code=1)
        if args.previous:
            prior = root / "previous"
            with tarfile.open(args.previous) as archive:
                archive.extractall(prior, filter="data")
            previous = prior / "package"
            for command, cli in [("add", previous), ("add", package), ("update", previous)]:
                version = json.loads((cli / "package.json").read_bytes())["version"]
                row, = run(command, skill, "--project", cli=cli,
                           host={"PI_CODING_AGENT": "1"} if cli == previous else None)
                installed, = run("list", skill, "--project", cli=cli)
                release = json.loads((Path(row["path"]) / "workpill-release.json").read_bytes())
                assert installed["version"] == release["version"] == version
            run("remove", skill, "--agent", "pi", "--project", cli=previous)
            run("add", skill, "--agent", "pi,claude-code", cli=previous)
            upgraded = run("add", skill)
            target = json.loads((package / "package.json").read_bytes())["version"]
            assert len(upgraded) == 2 and all(row["version"] == target for row in upgraded)
            assert run("add", skill) == upgraded
            run("remove", skill, "--agent", "pi,claude-code")
            print("通过：同一条 add 命令升级个人和项目安装、重复执行及旧版切回")
        run("add",skill,"--project",host={"PI_CODING_AGENT":"1"})
        shared = project / ".agents/skills" / skill
        assert shared.is_dir()
        a = run("add",skill,"--agent","codex,pi,grok,antigravity","--project")
        assert len(a)==1 and "/skill:workpill-ppt" in a[0]["next"]
        old = shared.resolve()
        run("add",skill,"--agent","pi","--project")
        with ThreadPoolExecutor() as pool:
            jobs=[pool.submit(run,"add",skill,"--agent",agent,"--project") for agent in ["codebuddy","claude-code"]]
            for job in jobs: job.result()
        assert len(run("list")) == 3
        run("remove",skill,"--agent","codex","--project")
        assert shared.is_dir()
        with ZipFile(run("add",skill,"--agent","workbuddy")[0]["path"]) as z:
            assert z.testzip() is None and "SKILL.md" in z.namelist()
            assert not any(n.endswith((".otf",".ttf")) for n in z.namelist())
        run("remove",skill,"--agent","workbuddy")
        run("remove",skill,"--agent","codebuddy","--project")
        dev = project/".codebuddy/skills"/skill
        dev.mkdir()
        (dev/"SKILL.md").write_text("development", encoding="utf-8")
        run("add",skill,"--agent","codebuddy","--project",code=1)
        assert (dev/"SKILL.md").read_text() == "development"

        # Surrogate next release exercises switching between two independent content trees.
        ref=package/"payload"/skill/"SKILL.md"
        ref.write_bytes(ref.read_bytes()+b"\n")
        file=package/"imports"/(skill+".json")
        manifest=json.loads(file.read_bytes())
        manifest["files"]["SKILL.md"]=sha256(ref.read_bytes()).hexdigest()
        file.write_text(json.dumps(manifest),encoding="utf-8")
        (old/"local-note.txt").write_text("keep",encoding="utf-8")
        run("add",skill,"--project",code=1)
        assert shared.resolve()==old and (old/"local-note.txt").read_text()=="keep"
        (old/"local-note.txt").unlink()
        run("add",skill,"--project")
        assert shared.resolve()!=old
        assert (shared/"SKILL.md").read_bytes()==ref.read_bytes()
        # Corrupt the next release; a rejected package must leave the current link usable.
        file.write_text(json.dumps({**manifest,"files":{**manifest["files"],"SKILL.md":"0"*64}}),encoding="utf-8")
        previous=shared.resolve()
        run("update",skill,"--agent","pi","--project",code=1)
        assert shared.resolve()==previous
        run("remove",skill,"--agent","grok,antigravity,pi,claude-code","--project")
        assert not shared.exists() and not run("list")
        assert (dev/"SKILL.md").read_text()=="development"
        print("通过：无交互宿主选择、并发多目标、重复安装、共享入口、导入包、开发版保护、升级与失败恢复、卸载")
if __name__=="__main__":
    main()
