"""根据 references/catalog.tsv 生成静态 HTML 总览与 agent 共用的场景索引。"""
import csv
from html import escape
from itertools import zip_longest
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path("assets/deck-specimens")
GALLERY = ROOT / "参考库.html"
SCENES = ("封面开场", "章节过渡", "目录与概览", "并列比较", "概念与关系",
          "流程与时间线", "案例图文", "数据与证据", "人物团队", "观点与收尾")


def entries():
    with (ROOT / "references/catalog.tsv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    for key in ("编号", "文件名"):
        if len({r[key] for r in rows}) != len(rows):
            raise ValueError(f"参考清单有重复的{key}")
    for r in rows:
        if not all(r.values()) or not re.fullmatch(r"[a-z0-9-]+", r["文件名"]):
            raise ValueError(f"参考资料不完整：{r}")
        if not set(r["场景"].split("、")).issubset(SCENES):
            raise ValueError(f"未知场景：{r['场景']}")
        for ext in ("html", "jpg"):
            if not (ROOT / ASSETS / f"{r['文件名']}.{ext}").is_file():
                raise ValueError(f"缺少 {r['文件名']}.{ext}")
    return rows


def interleave(rows):
    groups = {}
    for row in rows:
        source = row["编号"].rstrip("0123456789")
        groups.setdefault(source, []).append(row)
    return [row for line in zip_longest(*groups.values()) for row in line if row]


def card(r):
    item = {key: escape(value, quote=True) for key, value in r.items()}
    base = (ASSETS / item["文件名"]).as_posix()
    # Canvas sizes refer to the HTML, independently of the supplied preview JPEG.
    width, height = (1200, 750) if item["编号"].startswith("S") else (1280, 720)
    search = escape(" ".join(r.values()).lower(), quote=True)
    return f'''<a class="card" href="{base}.html" data-id="{item['编号']}" data-width="{width}" data-height="{height}" data-scenes="{item['场景']}" data-search="{search}">
<div class="thumb"><img loading="lazy" decoding="async" src="{base}.jpg" alt=""></div>
<div class="meta"><span>{item['场景']}</span><span class="ref">{item['编号']}</span></div>
<h2>{item['名称']}</h2><p>{item['适用说明']}</p></a>'''


def build():
    rows = entries()
    active = [s for s in SCENES if any(s in r["场景"].split("、") for r in rows)]
    ordered = [r for s in active for r in interleave([r for r in rows if r["场景"].split("、")[0] == s])]
    buttons = ['<button type="button" value="" aria-pressed="true">全部</button>']
    buttons.extend(f'<button type="button" value="{s}" aria-pressed="false">{s}</button>' for s in active)
    template = (ROOT / "assets/catalog-shell.html").read_text(encoding="utf-8")
    html = template.replace("{{FILTERS}}", "\n".join(buttons)).replace("{{COUNT}}", str(len(rows)))
    GALLERY.write_text(html.replace("{{CARDS}}", "\n".join(map(card, ordered))), encoding="utf-8")
    md = ["# PPT 设计参考库", "", f"[打开可搜索的 {len(rows)} 页总览](../参考库.html)。也可以在下方按场景或关键词查找。同一参考可出现在多个场景，编号用于回看来源。S 为原样张编号，P 为原版式页码。", "",
          "P01–P63 灰色版式由打工药丸原创，可按本项目的 [MIT 许可证](../LICENSE) 分发。"
          "S01–S20 样张改编自 huashu-design，保留[上游 MIT 许可证](../assets/deck-specimens/HUASHU-DESIGN-LICENSE.txt)。", "",
          "按当前材料决定如何使用参考，可以借鉴、组合，也可以独立构图。浏览总览后点击缩略图查看实际 HTML，详情中可打开单页或查看大图。", ""]
    for scene in active:
        md += [f"## {scene}", ""]
        for r in interleave([r for r in rows if scene in r["场景"].split("、")]):
            base = "../" + (ASSETS / r["文件名"]).as_posix()
            md.append(f"- [{r['编号']} {r['名称']}]({base}.html) · {r['适用说明']}  关键词：{r['搜索词']}。")
        md.append("")
    md += ["## 维护", "", "在同一目录添加单页 HTML 和同名 JPG，在 [catalog.tsv](catalog.tsv) 增加一行，从 skill 根目录运行 `python3 scripts/catalog.py` 更新两个索引。", ""]
    (ROOT / "references/specimens.md").write_text("\n".join(md), encoding="utf-8")
    print(f"{len(rows)} 条参考，{len(active)} 个场景。{GALLERY.name}")


if __name__ == "__main__":
    build()
