"""将 PDF 指定页渲染成可对照的整页 PNG。"""
import argparse
from pathlib import Path

from panels import open_pdf, pdf_images


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", type=Path)
    cli.add_argument("-o", "--output", type=Path, required=True, help="截图目录")
    cli.add_argument("--pages", type=int, nargs="+", help="从 1 开始的页码，默认全稿")
    cli.add_argument("--width", type=int, default=1600)
    args = cli.parse_args()
    with open_pdf(args.pdf) as doc:
        numbers = args.pages or range(1, len(doc) + 1)
        if args.width < 1 or any(n < 1 or n > len(doc) for n in numbers):
            cli.error("请检查渲染宽度和页码")
        args.output.mkdir(parents=True, exist_ok=True)
        for n, im in pdf_images(doc, numbers, args.width):
            dest = args.output / f"slide-{n:03d}.png"
            im.save(dest)
            print(dest)


if __name__ == "__main__":
    main()
