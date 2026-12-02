"""从最终校样生成可翻页、可下载的离线交付面板。"""
import argparse
import io
from pathlib import Path
import sys
from urllib.parse import quote
import os

from panels import atomic_write, data_url, file_digest, open_pdf, panel, pdf_images
from review import nearby_review, ready


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--review", type=Path, help="设计任务的代表页清单")
    mode.add_argument("--existing", action="store_true", help="仅给已有成品补预览面板")
    cli.add_argument("--pdf", type=Path, required=True, help="本次成稿的校样 PDF")
    cli.add_argument("--pptx", type=Path, help="对应的可编辑成品")
    cli.add_argument("--source", choices=["pptx", "html", "pdf"], required=True,
                     help="校样来自当前 PPTX、HTML 设计稿或用户给定 PDF")
    cli.add_argument("--title")
    cli.add_argument("-o", "--output", type=Path, required=True)
    args = cli.parse_args()
    manifest = args.review or nearby_review(args.output)
    if manifest:
        decision = ready(manifest)
    if args.output.suffix.lower() != ".html":
        cli.error("请用 .html 路径保存预览面板")
    if args.source == "pptx" and not args.pptx:
        cli.error("PPTX 校样需要对应的 --pptx")
    files = []
    for path, suffix, label in [(args.pptx, ".pptx", "下载可编辑 PPTX"), (args.pdf, ".pdf", "下载 PDF")]:
        if path is None:
            continue
        if not path.is_file() or path.suffix.lower() != suffix:
            cli.error(f"找不到对应的成品 {path}")
        url = quote(os.path.relpath(path.resolve(), args.output.resolve().parent).replace(os.sep, "/"))
        files.append({"name": path.name, "label": label, "url": url, "sha256": file_digest(path)})
    pages = []
    with open_pdf(args.pdf) as doc:
        if not len(doc):
            cli.error("PDF 没有页面")
        if args.pptx:
            from pptx import Presentation
            if len(Presentation(str(args.pptx)).slides) != len(doc):
                cli.error("PPTX 和 PDF 页数不一致，请重新生成同版校样")
        for number, image in pdf_images(doc, range(1, len(doc) + 1), 1440):
            raw = io.BytesIO()
            image.save(raw, format="JPEG", quality=88)
            pages.append({"label": f"第 {number} 页", "image": data_url(raw.getvalue(), "image/jpeg")})
    sources = {"pptx": "最终 PPTX 校样", "html": "HTML 设计稿预览", "pdf": "提供的 PDF 预览"}
    if manifest and decision != ready(manifest):
        cli.error("制作面板期间选型发生变化，请核对当前成品")
    atomic_write(args.output, panel({"title": args.title or (args.pptx or args.pdf).stem,
                                    "note": f"{sources[args.source]} · 共 {len(pages)} 页",
                                    "pages": pages, "files": files}))
    print(args.output.resolve())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))
