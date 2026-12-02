"""Read measured browser positions and construct native PowerPoint objects.
"""
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

EMU_PER_PT = 12700

ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "start": PP_ALIGN.LEFT,
         "right": PP_ALIGN.RIGHT, "end": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}


def parse_color(css):
    """'rgb(r,g,b)' / 'rgba(r,g,b,a)' → (RGBColor, alpha)。"""
    m = re.findall(r"[\d.]+", css or "")
    if len(m) < 3:
        return None, 0.0
    r, g, b = (int(float(v)) for v in m[:3])
    return RGBColor(r, g, b), (float(m[3]) if len(m) > 3 else 1.0)


def _alpha(clr_el, alpha):
    a = clr_el.makeelement(qn("a:alpha"), {})
    a.set("val", str(int(alpha * 100000)))
    clr_el.append(a)


class Builder:
    def __init__(self, cfg):
        self.cfg = cfg
        self.round_dir = os.path.join(cfg.asset_dir, "_round")

    # ── 文本 ──────────────────────────────────────────────
    def set_run_font(self, run, r):
        f = run.font
        f.size = Pt(r["fs"] * self.k)
        fw = str(r["fw"])
        f.bold = int(fw) >= 600 if fw.isdigit() else fw in ("bold", "bolder")
        f.italic = r.get("italic", False)
        f.underline = r.get("under", False)
        f.name = r["family"]           # 只设了 latin，中文要另外指定
        col, alpha = parse_color(r["color"])
        if col:
            f.color.rgb = col
        rPr = run._r.get_or_add_rPr()
        for tag, val in (("a:ea", r["family"]), ("a:cs", r["family"])):
            el = rPr.find(qn(tag))
            if el is None:
                el = rPr.makeelement(qn(tag), {})
                rPr.append(el)
            el.set("typeface", val)
        if r.get("ls"):
            rPr.set("spc", str(int(round(r["ls"] * self.k * 100))))   # 单位 1/100 pt
        alpha *= r.get("op", 1)              # 祖先链累乘的 CSS opacity
        if col and alpha < 1:
            solid = rPr.find(qn("a:solidFill"))
            if solid is not None and solid.find(qn("a:srgbClr")) is not None:
                _alpha(solid.find(qn("a:srgbClr")), alpha)

    def add_text(self, slide, e, box=None):
        """一个段落 → 一个文本框。

        宽度要放余量：视觉稿里这些框常是 flex 收缩包裹的，宽度恰好等于文字宽度，
        换到 PowerPoint 只要字体度量差一点点，最后一个字就会被挤到下一行。
        本来就是单行的段落直接关掉自动换行，从根上不可能折行。
        """
        k = self.k
        wrap = e.get("wrap", True)
        fs = e.get("fsMax") or e["fs"]     # 容器字号常常是继承来的小值，余量要按最大的字算
        pad = (fs * 0.25) if wrap else max(12.0, fs * 0.8)
        x, w = e["x"], e["w"] + pad
        ta = e.get("ta")
        if ta in ("center",):
            x -= pad / 2                   # 居中框两边一起放，视觉中心不动
        elif ta in ("right", "end"):
            x -= pad

        if box is None:
            box = slide.shapes.add_textbox(Pt(x * k), Pt(e["y"] * k), Pt(w * k), Pt(e["h"] * k))
        tf = box.text_frame
        tf.clear()
        tf.word_wrap = wrap
        tf.auto_size = None
        tf.vertical_anchor = MSO_ANCHOR.TOP
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

        paras = [[]]
        for r in e["runs"]:
            paras.append([]) if r.get("br") else paras[-1].append(r)
        paras = [p for p in paras if p] or [[]]

        for i, runs in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = ALIGN.get(ta, PP_ALIGN.LEFT)
            # 行距只对「这一段自己折了行」的框设。单行段落不设：量到的行盒高度比实际行间距
            # 大（那是字体行盒不是 CSS 行距），拿它当精确行距会把文字整体压下去；
            # 单行时交给 PowerPoint 按字号自然排，文字紧贴框顶，位置最准。
            if e.get("lines", 1) > 1 and e.get("lhEff"):
                p.line_spacing = Pt(e["lhEff"] * k)
            for r in runs:
                run = p.add_run()
                run.text = r["t"]
                self.set_run_font(run, r)
        return box

    # ── 形状 ──────────────────────────────────────────────
    def add_shape(self, slide, e):
        k = self.k
        rounded = e.get("radius", 0) >= 4
        shp = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
            Pt(e["x"] * k), Pt(e["y"] * k), Pt(e["w"] * k), Pt(e["h"] * k))
        shp.shadow.inherit = False
        op = e.get("op", 1)                # 祖先链累乘的 CSS opacity
        col, alpha = parse_color(e.get("bg"))
        alpha *= op
        if col and alpha > 0:
            shp.fill.solid()
            shp.fill.fore_color.rgb = col
            if alpha < 1:
                sf = shp.fill._xPr.find(qn("a:solidFill"))
                _alpha(sf.find(qn("a:srgbClr")), alpha)
        else:
            shp.fill.background()

        bcol, balpha = parse_color(e.get("bdc"))
        balpha *= op
        if e.get("bdw", 0) > 0 and bcol and balpha > 0:
            shp.line.color.rgb = bcol
            if balpha < 1:
                ln = shp.line._get_or_add_ln().find(qn("a:solidFill"))
                _alpha(ln.find(qn("a:srgbClr")), balpha)
            shp.line.width = Pt(e["bdw"] * k)
        else:
            shp.line.fill.background()

        if e.get("rot"):
            shp.rotation = -e["rot"]       # CSS 逆时针为负，PowerPoint 顺时针为正
        if rounded and e["w"] and e["h"]:
            # PowerPoint 的圆角是「短边的百分比」，换算回 CSS 的 px 半径
            shp.adjustments[0] = min(0.5, e["radius"] / min(e["w"], e["h"]))
        return shp

    # ── 图片 ──────────────────────────────────────────────
    def round_corners(self, path, radius_px, box_w):
        """PowerPoint 的图片没有圆角，把圆角烤进 PNG 的 alpha 通道。"""
        os.makedirs(self.round_dir, exist_ok=True)
        out = os.path.join(self.round_dir, f"{abs(hash((path, radius_px, box_w))) % 10**10}.png")
        if os.path.exists(out):
            return out
        im = Image.open(path).convert("RGBA")
        scale = im.width / box_w if box_w else 1
        r = int(min(radius_px * scale, min(im.size) / 2))
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1],
                                               radius=r, fill=255)
        im.putalpha(mask)
        im.save(out)
        return out

    def add_img(self, slide, e):
        k = self.k
        src = e.get("file") or e["src"]
        if not src:
            raise ValueError("页面图片缺少可读取的资源")
        path = src if os.path.isabs(src) else os.path.normpath(os.path.join(self.html_dir, src))
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        if e.get("radius", 0) >= 2:
            path = self.round_corners(path, e["radius"], e["w"])
        pic = slide.shapes.add_picture(path, Pt(e["x"] * k), Pt(e["y"] * k),
                                       Pt(e["w"] * k), Pt(e["h"] * k))
        # box-shadow: rgba(...) 0 0 0 Npx 在视觉稿里通常是硬描边，翻译成图片边框
        m = re.match(r"rgba?\(([^)]+)\)\s+0px\s+0px\s+0px\s+([\d.]+)px", e.get("shadow") or "")
        if m:
            col, alpha = parse_color("rgba(" + m.group(1) + ")")
            if col and alpha > 0:
                pic.line.color.rgb = col
                pic.line.width = Pt(float(m.group(2)) * k)
        return pic



def strip_slides(prs):
    """删掉模板自带的示例页；母版、版式、主题、色板一个不动。"""
    lst = prs.slides._sldIdLst
    for sld in list(lst):
        prs.part.drop_rel(sld.rId)
        lst.remove(sld)




def find_layout(prs, name):
    if not name:
        return next((layout for layout in prs.slide_layouts if layout.name.lower() == "blank"),
                    prs.slide_layouts[min(6, len(prs.slide_layouts) - 1)])
    matches = [layout for master in prs.slide_masters for layout in master.slide_layouts if layout.name == name]
    if len(matches) != 1:
        raise ValueError(f"版式名称必须唯一匹配: {name} ({len(matches)} 个匹配)")
    return matches[0]


def add_native(slide, el, spec, scale):
    rect = [Pt(el[key] * scale) for key in ("x", "y", "w", "h")]
    if spec["kind"] == "table":
        rows = spec["rows"]
        table = slide.shapes.add_table(len(rows), len(rows[0]), *rect).table
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                cell = table.cell(r, c)
                cell.text = value
                for paragraph in cell.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.name = spec["font"]
                        add_ea(run.font._rPr, spec["font"])
    else:
        data = CategoryChartData()
        data.categories = spec["categories"]
        for series in spec["series"]:
            data.add_series(series["name"], series["values"])
        types = {"bar": XL_CHART_TYPE.BAR_CLUSTERED, "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
                 "line": XL_CHART_TYPE.LINE, "pie": XL_CHART_TYPE.PIE}
        chart = slide.shapes.add_chart(types[spec["type"]], *rect, data).chart
        chart.font.name = spec["font"]
        add_ea(chart.font._rPr, spec["font"])
        chart.has_legend = len(spec["series"]) > 1


def add_ea(properties, name):
    el = properties.find(qn("a:ea"))
    if el is None:
        el = properties.makeelement(qn("a:ea"), {})
        properties.append(el)
    el.set("typeface", name)


def build(pages, output, cfg):
    prs = Presentation(cfg.template) if cfg.template else Presentation()
    if cfg.template:
        strip_slides(prs)
    else:
        prs.slide_width = Inches(13 + 1/3)
        prs.slide_height = round(prs.slide_width * pages[0]["h"] / pages[0]["w"])
    builder = Builder(cfg)
    builder.html_dir = str(cfg.asset_dir)
    for n, page in enumerate(pages, 1):
        if abs(page["w"] / page["h"] - prs.slide_width / prs.slide_height) > 0.015:
            raise ValueError(f"第 {n} 页画布宽高比与 PPTX 不同")
        builder.k = (prs.slide_width / EMU_PER_PT) / page["w"]
        layout = find_layout(prs, page.get("layout") or cfg.layout)
        slide = prs.slides.add_slide(layout)
        # Template placeholders and layout artwork remain available in PowerPoint.
        # New presentations use a blank layout without placeholders.
        bg, alpha = parse_color(page["background"])
        if bg and alpha > 0:
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = bg
        natives = {spec["id"]: spec for spec in page["native"]}
        bound = set()
        for el in page["els"]:
            kind = el["kind"]
            if kind == "native":
                add_native(slide, el, natives[el["id"]], builder.k)
            elif kind == "text":
                box = None
                if el.get("placeholder") is not None:
                    idx = int(el["placeholder"])
                    if not cfg.template or idx in bound:
                        raise ValueError(f"第 {n} 页占位符缺少模板或重复绑定: {idx}")
                    try:
                        box = slide.placeholders[idx]
                    except KeyError:
                        raise ValueError(f"第 {n} 页版式没有占位符 {idx}") from None
                    if not box.has_text_frame:
                        raise ValueError(f"第 {n} 页占位符 {idx} 不接受文本")
                    bound.add(idx)
                builder.add_text(slide, el, box)
            elif kind == "shape":
                builder.add_shape(slide, el)
            else:
                builder.add_img(slide, el)
    prs.save(str(output))
