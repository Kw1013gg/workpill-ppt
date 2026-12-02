#!/usr/bin/env python3
"""Create an editable seven-weight comparison using a project's own words and figures."""
import argparse
import html
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
from font_data import FONTS, catalog, load_face
from fonts import embed

CANVAS = (1280,720)


def fit(samples, text, maximum, width):
    # Measure the widest weight; one size per column keeps every row comparable.
    measure = 0
    for face in samples:
        _,font=load_face(face)
        cmap=font.getBestCmap()
        missing={ch for ch in text if ord(ch) not in cmap}
        if missing:
            raise ValueError(f"{face['style']} 缺少字符：{''.join(sorted(missing))}")
        widths=font['hmtx'].metrics
        advance=sum(widths[cmap[ord(ch)]][0] for ch in text)
        measure=max(measure,advance/font['head'].unitsPerEm)
    size=min(maximum, int(width / max(measure*1.05,0.01)))
    if size<16:
        raise ValueError("样本文字太长，请选取代表性短句或较短的数字与单位")
    return size


def build(title, text, data):
    faces = [f for f in catalog() if f["family"]=="Source Han Sans SC"]
    faces.sort(key=lambda f:f["weight"])
    if len(faces)!=7:
        raise ValueError("思源黑体目录应包含七个静态字重")
    regular=next(f for f in faces if f["style"]=="Regular")
    bold=next(f for f in faces if f["style"]=="Bold")
    size=fit(faces,text,33,600)
    data_size=fit(faces,data,33,335)
    elements=[(title,64,30,1152,66,fit([bold],title,45,1140),bold,"181715")]
    for label,x,w in [("字重",65,195),("标题样本",277,595),("数字与单位",898,320)]:
        elements.append((label,x,113,w,33,20,regular,"605A53"))
    for index,face in enumerate(faces):
        y=163+index*76
        elements += [(face["style"],65,y+5,197,48,23,regular,"605A53"),
                     (text,277,y,600,61,size,face,"141311"),(data,898,y,335,61,data_size,face,"141311")]
    return elements


def save_html(elements,path):
    css=quote(os.path.relpath(FONTS/"fonts.css",path.parent).replace(os.sep,"/"),safe="/.")
    chunks=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+html.escape(elements[0][0])+'</title>',
            f'<link rel="stylesheet" href="{css}"><style>html,body{{margin:0;width:1280px;height:720px;background:#FCFAF7}}body{{position:relative;font-family:"Source Han Sans SC";font-synthesis:none}}p{{position:absolute;white-space:nowrap;margin:0;line-height:1.24}}</style><body>']
    for text,x,y,w,h,size,face,col in elements:
        chunks.append(f'<p style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;font-size:{size}px;font-weight:{face["weight"]};color:#{col}">{html.escape(text)}</p>')
    chunks.append('</body></html>')
    path.write_text('\n'.join(chunks),encoding='utf-8')


def save_pptx(elements,path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Emu,Pt
    def px(value): return Emu(value*9525)
    deck=Presentation()
    deck.slide_width,deck.slide_height=map(px,CANVAS)
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb=RGBColor.from_string("FCFAF7")
    for text,x,y,w,h,size,face,col in elements:
        shape=slide.shapes.add_textbox(px(x),px(y),px(w),px(h))
        frame=shape.text_frame
        frame.margin_left=frame.margin_right=frame.margin_top=frame.margin_bottom=0
        frame.word_wrap=False
        run=frame.paragraphs[0].add_run()
        run.text=text
        run.font.name=face["office"]
        run.font.bold=face["slot"]=="bold"
        run.font.size=Pt(size*0.75)
        run.font.color.rgb=RGBColor.from_string(col)
        ea=OxmlElement("a:ea")
        ea.set("typeface",face["office"])
        run._r.get_or_add_rPr().append(ea)
    with TemporaryDirectory() as tmp:
        raw=Path(tmp)/'comparison.pptx'
        deck.save(raw)
        return embed(raw,path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title",default="思源黑体字重对照")
    parser.add_argument("--text",required=True,help="本稿的代表性中文短句")
    parser.add_argument("--data",required=True,help="业务数值与单位")
    parser.add_argument("--html",type=Path)
    parser.add_argument("--pptx",type=Path)
    args=parser.parse_args()
    if not (args.html or args.pptx): parser.error("指定 --html 和/或 --pptx")
    for path in (args.html,args.pptx):
        if path: path.parent.mkdir(parents=True,exist_ok=True)
    elements=build(args.title,args.text,args.data)
    if args.html:save_html(elements,args.html)
    if args.pptx:save_pptx(elements,args.pptx)


if __name__=="__main__":
    main()
