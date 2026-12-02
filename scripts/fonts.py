#!/usr/bin/env python3
"""Analyze, embed and verify editable fonts in a PowerPoint Open XML package."""
import argparse
import hashlib
import json
import os
import posixpath
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as X
from font_data import catalog, load_face, office_face, subset_binary, unpack_eot, wrap_eot
from font_usage import Deck, NS, q, rel_target, rels_name

PRES = "ppt/presentation.xml"
RELS = rels_name(PRES)
CT = "[Content_Types].xml"
FONT_TYPE = "application/x-fontdata"
FONT_REL = NS["r"] + "/font"
SLOTS = ("regular", "bold", "italic", "boldItalic")


def serialized(root):
    return X.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def embeds(deck):
    rels = {e.get("Id"):e for e in deck.root(RELS)}
    result = {}
    for entry in deck.root(PRES).findall("p:embeddedFontLst/p:embeddedFont", NS):
        font = entry.find(q("p", "font"))
        if font is None or not font.get("typeface"):
            raise ValueError("嵌入清单缺少家族名称")
        for node in entry:
            slot = X.QName(node).localname
            if slot not in SLOTS:
                continue
            key = (font.get("typeface"), slot)
            rid = node.get(q("r","id"))
            rel = rels.get(rid)
            if key in result or rel is None or rel.get("Type") != FONT_REL or rel.get("TargetMode") == "External":
                raise ValueError(f"字形关系无效 {key} {rid}")
            part = rel_target(PRES, rel.get("Target"))
            if part not in deck.parts:
                raise ValueError(f"字形数据缺失 {key}: {part}")
            result[key] = part
    return result


def get_face(name, slot):
    for face in catalog():
        if face["office"].casefold()==name.casefold() and face["slot"]==slot:
            return face
    # Accept localized legacy family names from a customer presentation.
    for face in catalog():
        if face["slot"] == slot and name.casefold() in {a.casefold() for a in face["aliases"]}:
            if name.casefold() == face["family"].casefold() and name.casefold() != face["office"].casefold():
                continue
            # A shared alias such as 思源黑体 refers to the family's base face.
            matches = [f for f in catalog() if f["slot"]==slot and name in f["aliases"]]
            return next((f for f in matches if f["office"]==f["family"]),face)
    return None


def required(deck):
    usages, declarations = deck.usage()
    matched, external = {}, []
    for (name,slot),hit in usages.items():
        face = get_face(name,slot)
        if face:
            matched[name,slot] = face
        else:
            external.append({"family":name,"slot":slot,"parts":sorted(hit["parts"])})
    return usages, declarations, matched, external


def analyze(deck):
    usages, declarations, matched, external = required(deck)
    already = embeds(deck)
    return {"used":[{"family":name,"slot":slot,"parts":sorted(hit["parts"]),
                     "catalog":(name,slot) in matched,"embedded":already.get((name,slot)),
                     "characters":len(hit["chars"])} for (name,slot),hit in usages.items()],
            "embedded":[{"family":key[0],"slot":key[1],"part":part} for key,part in already.items()],
            "declarations":declarations}


def missing_glyphs(font, chars):
    cmap = font.getBestCmap()
    return sorted(ch for ch in chars if not cmap.get(ord(ch)))


def selected_binary(face, hit, subset):
    raw, font = load_face(face)
    if subset and hit["chars"] and not any(p.startswith("ppt/charts/") for p in hit["parts"]) and not font["OS/2"].fsType & 0x100:
        return subset_binary(face["file"], "".join(sorted(hit["chars"]))),font
    return raw,font


def verify_deck(deck):
    usages, _, matched, external = required(deck)
    has = embeds(deck)
    verified = []
    types = deck.root(CT)
    defaults = {entry.get("Extension"):entry.get("ContentType") for entry in types if entry.tag==q("ct","Default")}
    overrides = {entry.get("PartName"):entry.get("ContentType") for entry in types if entry.tag==q("ct","Override")}
    for key, part in has.items():
        if overrides.get("/"+part, defaults.get(part.rsplit(".",1)[-1])) != FONT_TYPE:
            raise ValueError(f"字体部件内容类型不兼容：{part}")
    for key,face in matched.items():
        if key not in has:
            raise ValueError(f"未嵌入字库中使用的字形：{key}")
        part = has[key]
        sfnt = unpack_eot(deck.z.read(part))
        raw,font = load_face(face)
        subset_enabled = deck.root(PRES).get("saveSubsetFonts") in ("1","true")
        mode = "full"
        if sfnt != raw and subset_enabled:
            mode = "subset"
            raw, font = selected_binary(face, usages[key], True)
        if sfnt != raw:
            raise ValueError(f"字体数据与选定字形不一致：{key}，{part}")
        missing = missing_glyphs(font, usages[key]["chars"])
        if missing:
            raise ValueError(f"{key} 缺字：{''.join(missing[:60])}")
        verified.append({"family":key[0],"slot":key[1],"weight":face["weight"],"style":face["style"],
                         "part":part,"mode":mode,"sha256":hashlib.sha256(raw).hexdigest(),"font_bytes":len(raw)})
    if matched and deck.root(PRES).get("embedTrueTypeFonts") not in ("1","true"):
        raise ValueError("PPTX 未声明嵌入字体")
    return {"verified":verified, "preserved_external":[x for x in external if (x["family"],x["slot"]) in has],
            "external_not_embedded":[x for x in external if (x["family"],x["slot"]) not in has]}


def embed(source, output, subset=False):
    if source.resolve() == output.resolve():
        raise ValueError("请选择独立输出路径以保留原件")
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp = tempfile.mkstemp(prefix=".workpill-",suffix=".pptx",dir=output.parent)
    os.close(fd)
    try:
        with ZipFile(source) as z:
            if any(n.startswith("_xmlsignatures/") for n in z.namelist()):
                raise ValueError("文件含数字签名，请提供可编辑副本")
            deck = Deck(z)
            used,_,matched,_ = required(deck)
            existing = embeds(deck)
            pres, rels, types = deck.root(PRES),deck.root(RELS),deck.root(CT)
            entries = pres.find(q("p","embeddedFontLst"))
            if matched and entries is None:
                entries = X.Element(q("p","embeddedFontLst"))
                following = {"custShowLst","photoAlbum","custDataLst","kinsoku","defaultTextStyle","modifyVerifier","extLst"}
                idx = next((i for i,n in enumerate(pres) if X.QName(n).localname in following),len(pres))
                pres.insert(idx,entries)
            changed = {}
            rel_by_id = {e.get("Id"):e for e in rels}
            refs = defaultdict(int)
            for key,part in existing.items(): refs[part]+=1
            for key,face in sorted(matched.items()):
                raw,font = selected_binary(face,used[key],subset)
                missing = missing_glyphs(font,used[key]["chars"])
                if missing:
                    raise ValueError(f"{key} 缺字：{''.join(missing[:60])}，请先排版替换")
                old = existing.get(key)
                if old:
                    try:
                        if unpack_eot(z.read(old))==raw:
                            continue
                    except ValueError:
                        pass
                name,slot = key
                entry = next((e for e in entries if e.find(q("p","font")).get("typeface")==name),None)
                if entry is None:
                    entry = X.SubElement(entries,q("p","embeddedFont"))
                    X.SubElement(entry,q("p","font"),typeface=name)
                node = entry.find(q("p",slot))
                if old and refs[old]==1:
                    part = old
                else:
                    nonce = 1
                    while f"rIdWorkpill{nonce}" in rel_by_id or f"ppt/fonts/workpill{nonce}.fntdata" in deck.parts or f"ppt/fonts/workpill{nonce}.fntdata" in changed:
                        nonce+=1
                    rid = f"rIdWorkpill{nonce}"
                    part = f"ppt/fonts/workpill{nonce}.fntdata"
                    rel_by_id[rid]=X.SubElement(rels,q("rel","Relationship"),Id=rid,Type=FONT_REL,
                                                Target=posixpath.relpath(part,"ppt"))
                    if node is None:
                        node = X.Element(q("p",slot))
                        index = next((i for i,e in enumerate(entry) if X.QName(e).localname in SLOTS and SLOTS.index(X.QName(e).localname)>SLOTS.index(slot)),len(entry))
                        entry.insert(index,node)
                    node.set(q("r","id"),rid)
                if subset and raw != load_face(face)[0]:
                    from io import BytesIO
                    from font_data import TTFont
                    font = TTFont(BytesIO(raw),lazy=True)
                changed[part] = wrap_eot(face,raw,font)
            if matched:
                pres.set("embedTrueTypeFonts","1")
                pres.set("saveSubsetFonts","1" if subset else "0")
                if not any(n.get("Extension")=="fntdata" for n in types):
                    X.SubElement(types,q("ct","Default"),Extension="fntdata",ContentType=FONT_TYPE)
                changed.update({PRES:serialized(pres), RELS:serialized(rels), CT:serialized(types)})
            with ZipFile(tmp,"w",ZIP_DEFLATED,compresslevel=3) as out:
                for entry in z.infolist():
                    data = changed.pop(entry.filename,None)
                    out.writestr(entry,z.read(entry) if data is None else data)
                for path,data in changed.items(): out.writestr(path,data)
        with ZipFile(tmp) as z:
            result=verify_deck(Deck(z))
        os.replace(tmp,output)
        result["output"]=str(output)
        return result
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for cmd in ("analyze","embed","verify"):
        p=sub.add_parser(cmd)
        p.add_argument("input",type=Path)
        if cmd=="embed":
            p.add_argument("output",type=Path)
            p.add_argument("--subset",action="store_true",help="放映精简版，仅对准许子集化且用字可确定的字形处理")
        p.add_argument("--json",type=Path,help="写入可复核报告")
    args=parser.parse_args()
    if args.action=="embed":
        result=embed(args.input,args.output,args.subset)
    else:
        with ZipFile(args.input) as z:
            result=(analyze if args.action=="analyze" else verify_deck)(Deck(z))
    report=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.json: args.json.write_text(report,encoding="utf-8")
    else: print(report,end="")
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError,KeyError,OSError) as error:
        sys.exit(str(error))
