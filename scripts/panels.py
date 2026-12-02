"""Local offline panels and PDF page proofs."""
import base64
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import tempfile

from PIL import Image


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        temporary = Path(fp.name)
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def data_url(raw, mime):
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def file_digest(path):
    digest = sha256()
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sample_image(path):
    raw = path.read_bytes()
    with Image.open(io.BytesIO(raw)) as im:
        mime = Image.MIME.get(im.format)
        im.verify()
    if mime not in {"image/jpeg", "image/png", "image/webp"}:
        raise ValueError(f"代表页需使用 PNG、JPEG 或 WebP 截图：{path}")
    return data_url(raw, mime)


def read_panel_data(html):
    match = re.search(r'<script type="application/json" id="content">(.*?)</script>', html, re.S)
    if not match:
        raise ValueError("请选择 review show 或 deliver 生成的面板")
    return json.loads(match[1])


def panel(data, *, view_key=""):
    assets = Path(__file__).resolve().parents[1] / "assets"
    template = (assets / "review-panel.html").read_text(encoding="utf-8")
    template = template.replace("__WORKPILL_STYLE__", (assets / "review-panel.css").read_text(encoding="utf-8"))
    template = template.replace("__WORKPILL_SCRIPT__", (assets / "review-panel.js").read_text(encoding="utf-8"))
    template = template.replace("__WORKPILL_LOGO__", data_url((assets / "work-pills-mark.png").read_bytes(), "image/png"))
    template = template.replace("__WORKPILL_VIEW_KEY__", view_key)
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("__WORKPILL_DATA__", encoded).encode("utf-8")


def pdf_images(pdf, numbers, width):
    for number in numbers:
        page = pdf[number - 1]
        try:
            bitmap = page.render(scale=width / page.get_width())
            try:
                yield number, bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()


def open_pdf(path):
    import pypdfium2 as pdfium
    return pdfium.PdfDocument(str(path))
