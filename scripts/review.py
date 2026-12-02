"""展示三组代表页；在后续回合记录用户选型并检查版本。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from panels import atomic_write, panel, read_panel_data, sample_image


def nonempty(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"请填写 {field}")
    return value.strip()


def load_review(path):
    path = Path(path).resolve()
    spec = json.loads(path.read_text(encoding="utf-8"))
    title = nonempty(spec["title"], "title")
    roles = spec["roles"]
    if not isinstance(roles, list) or len(roles) not in (1, 2):
        raise ValueError("请指定两个真实页型；仅设计一页时填一个页型")
    roles = [nonempty(role, "roles") for role in roles]
    directions = spec["directions"]
    if set(directions) != {"A", "B", "C"}:
        raise ValueError("需同时展示 A、B、C 三组代表页")
    groups = []
    unique = set()
    for key in "ABC":
        item = directions[key]
        paths = item["pages"]
        if not isinstance(paths, list) or len(paths) != len(roles):
            raise ValueError(f"{key} 组必须使用与其他组相同数量及顺序的代表页")
        pages = [{"label": role, "image": sample_image(path.parent / name)}
                 for role, name in zip(roles, paths)]
        unique.add(tuple(p["image"] for p in pages))
        groups.append({"title": f"{key} · " + nonempty(item["name"], "name"),
                       "reason": nonempty(item["reason"], "reason"), "pages": pages})
    if len(unique) != 3:
        raise ValueError("两组的全部截图相同，请展示三个不同的设计")
    refs = [{"label": nonempty(r["label"], "参考名称"), "image": sample_image(path.parent / r["image"])}
            for r in spec.get("references", [])]
    brief = nonempty(spec["brief"], "本次设计范围 brief")
    data = {"title": title, "note": brief + "　请在对话中选择 A、B、C，也可按页型组合。",
            "groups": groups, "references": refs}
    record = path.parent / f".{path.name}.workpill-state.json"
    return roles, record, data


def save(record, state):
    atomic_write(record, json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8"))


def saved_selection(path, record, data):
    """A template-only upgrade preserves the choice bound to the original, intact snapshot."""
    if not record.is_file():
        return None
    state = json.loads(record.read_text(encoding="utf-8"))
    revision = state.get("revision", "")
    if state.get("project") != str(path.resolve()) or not re.fullmatch(r"[0-9a-f]{16}", revision):
        return None
    preview = path.parent / f"{path.stem}-代表页-{revision}.html"
    if not preview.is_file():
        return None
    snapshot = preview.read_bytes()
    if sha256(snapshot).hexdigest()[:16] != revision:
        return None
    if read_panel_data(snapshot.decode("utf-8")) != data:
        return None
    return state


def current_review(path):
    path = Path(path).resolve()
    roles, record, data = load_review(path)
    if not record.is_file():
        raise ValueError("先运行 review show，打开三组代表页，等待用户选择")
    state = saved_selection(path, record, data)
    if state is None:
        raise ValueError("样稿、任务或面板已经变更，请重新展示本版并等用户选择")
    return roles, state["revision"], record, state


def ready(path):
    roles, _, _, state = current_review(path)
    if len(state.get("choices", [])) != len(roles) or not state.get("reply"):
        raise ValueError("三组代表页尚待用户选择，当前只能展示或修改样页")
    return state


def nearby_review(output):
    """A conversion in an active deck's folder uses that folder's selection."""
    for folder in Path(output).resolve().parents:
        reviews = sorted(folder.glob(".*.workpill-state.json"))
        manifests = [folder / p.name[1:-len(".workpill-state.json")] for p in reviews]
        if len(manifests) > 1:
            raise ValueError("此目录有多份选型，请传入本次任务的 --review 清单")
        if manifests:
            return manifests[0]
    return None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="command", required=True)
    for name in ("show", "select", "ready"):
        cmd = subs.add_parser(name)
        cmd.add_argument("manifest", type=Path)
        if name == "select":
            cmd.add_argument("--version", required=True)
            cmd.add_argument("--choices", nargs="+", choices=list("ABC"), required=True)
            cmd.add_argument("--reply", required=True, help="本次展示后用户作出选择的原话")
    args = cli.parse_args()
    if args.command == "show":
        path = args.manifest.resolve()
        _, record, data = load_review(path)
        state = saved_selection(path, record, data) or {"project": str(path)}
        content = panel(data)
        revision = sha256(content).hexdigest()[:16]
        preview = path.parent / f"{path.stem}-代表页-{revision}.html"
        state["revision"] = revision
        atomic_write(preview, content)
        save(record, state)
        print(f"{preview}\n版本 {revision}")
    elif args.command == "ready":
        print(json.dumps(ready(args.manifest), ensure_ascii=False))
    else:
        roles, revision, record, state = current_review(args.manifest)
        if args.version != revision:
            raise ValueError("选择与本次展示的版本不符")
        choices = args.choices * len(roles) if len(args.choices) == 1 else args.choices
        if len(choices) != len(roles):
            raise ValueError("整组选一个字母，混选时按页型顺序各选一个")
        state.update(choices=choices, roles=roles, reply=nonempty(args.reply, "用户的选择原话"))
        save(record, state)
        print(json.dumps(state, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        sys.exit(str(error))
