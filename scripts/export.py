#!/usr/bin/env python3
"""Make a deck preview, browser PDF or editable PowerPoint from local HTML."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def files_for(path):
    files = sorted(path.glob("*.html"), key=lambda p: p.name) if path.is_dir() else [path]
    if not files or any(not p.is_file() or p.suffix.lower() != ".html" for p in files):
        raise ValueError(f"找不到 HTML 页面: {path}")
    return [p.resolve() for p in files]


def index_html(files, args):
    template = (ROOT / "assets/deck_index.html").read_text()
    entries = [{"file": os.path.relpath(f, args.output.parent), "label": f.stem} for f in files]
    # Inline JS strings cannot terminate the enclosing script, including unusual filenames.
    manifest = json.dumps(entries, ensure_ascii=False).replace("<", "\\u003c")
    template = re.sub(r"window.DECK_MANIFEST = \[.*?\];",
                      lambda _: "window.DECK_MANIFEST = " + manifest + ";", template, count=1, flags=re.S)
    template = template.replace("window.DECK_WIDTH = 1920;", f"window.DECK_WIDTH = {args.width};")
    template = template.replace("window.DECK_HEIGHT = 1080;", f"window.DECK_HEIGHT = {args.height};")
    return template


def verify_pages(path, refs):
    from pptx import Presentation
    prs = Presentation(str(path))
    if len(prs.slides) != len(refs):
        raise ValueError(f"页数不符: HTML {len(refs)} 页，PPTX {len(prs.slides)} 页")
    for number, (slide, reference) in enumerate(zip(prs.slides, refs), 1):
        actual = "".join(s.text for s in slide.shapes if s.has_text_frame)
        expected = Counter("".join(reference.split()).casefold())
        available = Counter("".join(actual.split()).casefold())
        missing = expected - available
        if missing:
            raise ValueError(f"第 {number} 页丢失正文字符: {''.join(missing.elements())[:80]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=["preview", "pdf", "pptx"])
    parser.add_argument("source", type=Path, help="单份 HTML 或按文件名排列的逐页 HTML 目录")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--route", choices=["structured", "rendered"], default="structured")
    parser.add_argument("--selector", help="视觉路线或 PDF 的逐页 CSS 选择器；默认每个文件的 body")
    parser.add_argument("--template", type=Path, help="视觉路线继承母版/版式的原始 PPTX")
    parser.add_argument("--layout", help="模板默认版式名；各页可用 data-pptx-layout 覆盖")
    parser.add_argument("--width", type=int, help="HTML 视口宽度")
    parser.add_argument("--height", type=int, help="HTML 视口高度")
    parser.add_argument("--unembedded", action="store_true", help="仅生成待检查的 PPTX 中间稿")
    parser.add_argument("--review", type=Path, help="全稿制作前核对本次代表页的选择")
    parser.add_argument("--sample", action="store_true", help="仅渲染一组代表页，最多两页")
    parser.add_argument("--external-renderer", choices=["chrome", "msedge", "custom"],
                        help="内置浏览器无法完成本项操作时，显式选择本次后台导出渲染器")
    args = parser.parse_args()
    if args.sample and args.review:
        parser.error("样页渲染与全稿制作分别运行")
    if not args.sample and not args.review and args.format in ("pdf", "pptx"):
        from review import nearby_review
        args.review = nearby_review(args.output)
    if args.review:
        from review import ready
        decision = ready(args.review)
    args.width = args.width or (1280 if args.format == "pptx" and args.route == "structured" else 1920)
    args.height = args.height or round(args.width * 9 / 16)
    if min(args.width, args.height) <= 0:
        parser.error("画布宽高需为正数")
    if args.layout and not args.template:
        parser.error("--layout 需要客户 --template")
    if args.template and (args.format != "pptx" or args.route != "rendered"):
        parser.error("--template 用于 pptx --route rendered")
    if args.template and not args.template.is_file():
        parser.error("找不到模板")
    args.output = args.output.resolve()
    files = files_for(args.source)
    if args.sample and len(files) > 2:
        parser.error("一组代表页最多两页")
    if args.output in files or (args.template and args.output == args.template.resolve()):
        parser.error("请输入与源稿或模板不同的输出路径")
    if args.source.is_dir() and args.format == "preview" and args.output.parent == args.source.resolve():
        parser.error("请将概览 HTML 放在逐页 HTML 目录外，以免下次将其当作内容页")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent, prefix=".workpill-") as temp:
        stage = Path(temp)
        if args.format == "preview":
            if args.selector:
                parser.error("逐页目录可生成概览；单文件分节请直接浏览其原始播放外壳")
            dest = stage / "preview.html"
            dest.write_text(index_html(files, args))
        else:
            cfg = vars(args).copy()
            dest = stage / ("slides.pdf" if args.format == "pdf" else "draft.pptx")
            result = stage / "measurements.json"
            catalog = ROOT / "assets/fonts/catalog.json"
            cfg.update(mode=args.route if args.format == "pptx" else "pdf", files=files,
                       temp=stage, output=dest, result=result,
                       faces=json.loads(catalog.read_text())["faces"] if catalog.is_file() else [])
            job = stage / "job.json"
            job.write_text(json.dumps(cfg, default=str, ensure_ascii=False))
            env = os.environ.copy()
            # Codex ships these Node packages; system installations use ordinary npm resolution.
            bundled = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node"
            if (bundled / "node_modules").is_dir():
                env["NODE_PATH"] = os.pathsep.join(filter(None, [env.get("NODE_PATH"), str(bundled / "node_modules")]))
            node = shutil.which("node") or str(bundled / "bin/node")
            subprocess.run([node, str(ROOT / "scripts/browser.cjs"), str(job)], check=True, env=env)
            if args.format == "pptx":
                measured = json.loads(result.read_text())
                if args.route == "rendered":
                    from rendered_pptx import build
                    args.asset_dir = stage
                    build(measured["pages"], dest, args)
                verify_pages(dest, measured["refs"])
                if not args.unembedded:
                    embedded = stage / "embedded.pptx"
                    fonts = ROOT / "scripts/fonts.py"
                    subprocess.run([sys.executable, str(fonts), "embed", str(dest), str(embedded)], check=True)
                    subprocess.run([sys.executable, str(fonts), "verify", str(embedded)], check=True)
                    dest = embedded
        if args.review and ready(args.review) != decision:
            raise ValueError("导出期间代表页选择发生变化，请用最新选择核对成稿")
        if args.sample and args.format == "pdf":
            from panels import open_pdf
            with open_pdf(dest) as doc:
                if len(doc) > 2:
                    raise ValueError("一组代表页最多两页")
        if args.sample and args.format == "pptx" and len(measured["refs"]) > 2:
            raise ValueError("一组代表页最多两页")
        os.replace(dest, args.output)
    print(args.output)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
