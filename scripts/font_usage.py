"""Resolve DrawingML text, theme, layout/master and paragraph fonts for editable decks."""
import posixpath
import re
import unicodedata
from collections import Counter, defaultdict
from functools import cached_property
from pathlib import PurePosixPath
from lxml import etree as X

NS = dict(p="http://schemas.openxmlformats.org/presentationml/2006/main",
          a="http://schemas.openxmlformats.org/drawingml/2006/main",
          c="http://schemas.openxmlformats.org/drawingml/2006/chart",
          r="http://schemas.openxmlformats.org/officeDocument/2006/relationships",
          rel="http://schemas.openxmlformats.org/package/2006/relationships",
          ct="http://schemas.openxmlformats.org/package/2006/content-types")


def q(prefix, tag):
    return "{%s}%s" % (NS[prefix], tag)


def xml(payload):
    return X.fromstring(payload, parser=X.XMLParser(resolve_entities=False, no_network=True))


def rel_target(part, target):
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target)).lstrip("/")


def rels_name(part):
    path = PurePosixPath(part)
    return str(path.parent / "_rels" / (path.name + ".rels"))


def element_value(nodes, key, default=""):
    for node in nodes:
        if node is not None and key in node.attrib:
            return node.get(key)
    return default


def find_face(styles, script):
    for node in styles:
        if node is not None:
            face = node.find(q("a", script))
            if face is not None and face.get("typeface"):
                return face.get("typeface")
    return ""


def style_slot(styles):
    bold = element_value(styles, "b") in ("true", "1")
    italic = element_value(styles, "i") in ("true", "1")
    return ("boldItalic" if italic else "bold") if bold else ("italic" if italic else "regular")


def text_script(char):
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return "ea"
    if "ARABIC" in unicodedata.name(char, "") or "HEBREW" in unicodedata.name(char, ""):
        return "cs"
    return "latin"


class Deck:
    def __init__(self, archive):
        self.z = archive
        self.parts = set(archive.namelist())
        self._xml = {}
        self._rels = {}

    def root(self, part):
        if part and part in self.parts:
            if part not in self._xml:
                self._xml[part] = xml(self.z.read(part))
            return self._xml[part]

    def rels(self, part, kind):
        if part not in self._rels:
            result = defaultdict(list)
            root = self.root(rels_name(part)) if part else None
            if root is not None:
                for rel in root:
                    if rel.get("TargetMode") != "External":
                        result[rel.get("Type").split("/")[-1]].append(rel_target(part, rel.get("Target")))
            self._rels[part] = result
        return self._rels[part].get(kind, ())

    def first(self, part, kind):
        return next(iter(self.rels(part, kind)), "")

    @cached_property
    def placeholders(self):
        result = {}
        for part in self.parts:
            if re.fullmatch(r"ppt/(slideLayouts/slideLayout|slideMasters/slideMaster)\d+\.xml", part):
                rows = []
                for sp in self.root(part).iter(q("p", "sp")):
                    ph = sp.find(".//p:ph", NS)
                    if ph is not None:
                        rows.append((ph.get("idx", "0"), ph.get("type", "obj"), sp))
                result[part] = rows
        return result

    def resolve_theme(self, value, script, theme, lang):
        if not value.startswith(("+mj-", "+mn-")) or theme is None:
            return value
        group = "majorFont" if value.startswith("+mj-") else "minorFont"
        branch = theme.find(".//a:fontScheme/a:" + group, NS)
        if branch is None:
            return value
        if script == "ea":
            lang = lang.lower()
            region = "Jpan" if lang.startswith("ja") else "Hang" if lang.startswith("ko") else "Hant" if any(i in lang for i in ("tw","hk","mo","hant")) else "Hans"
            face = branch.find(f"a:font[@script='{region}']", NS)
            if face is not None and face.get("typeface"):
                return face.get("typeface")
        face = branch.find(q("a", script))
        return face.get("typeface") if face is not None and face.get("typeface") else value

    def usage(self):
        used = defaultdict(lambda: {"parts":set(), "chars":set(), "count":0})
        declarations = {}
        def record(face, slot, part, chars):
            if not face:
                return
            hit = used[face,slot]
            hit["parts"].add(part)
            hit["chars"].update(chars)
            hit["count"] += 1

        presentation = self.root("ppt/presentation.xml")
        defaults = presentation.find("p:defaultTextStyle", NS)
        for slide in sorted(self.parts):
            if not re.fullmatch(r"ppt/slides/slide\d+\.xml", slide):
                continue
            layout = self.first(slide, "slideLayout")
            master = self.first(layout, "slideMaster")
            theme = self.root(self.first(master, "theme"))
            for part in [slide, *self.rels(slide, "chart"), *self.rels(slide, "notesSlide")]:
                root = self.root(part)
                if root is None:
                    raise ValueError(f"无法找到幻灯片关联部件：{part}")
                for paragraph in root.iter(q("a","p")):
                    pp = paragraph.find(q("a","pPr"))
                    lvl = int(element_value([pp],"lvl","0")) + 1
                    size_style = "a:lvl%dpPr/a:defRPr" % lvl
                    body = paragraph.getparent()
                    sp = next(paragraph.iterancestors(q("p","sp")),None)
                    ph = sp.find(".//p:ph",NS) if sp is not None else None
                    typ = ph.get("type","obj") if ph is not None else "obj"
                    layers = []
                    if ph is not None and part == slide:
                        match = next((row for row in self.placeholders.get(layout, ()) if row[0] == ph.get("idx","0")),None)
                        if match:
                            typ = match[1]
                            layers.append(match[2].find("p:txBody/a:lstStyle/"+size_style,NS))
                            parent = next((row[2] for row in self.placeholders.get(master,()) if row[1] == typ),None)
                            if parent is not None:
                                layers.append(parent.find("p:txBody/a:lstStyle/"+size_style,NS))
                    heading = typ in ("title","ctrTitle")
                    master_kind = "titleStyle" if heading else "bodyStyle" if typ in ("body","obj") and ph is not None else "otherStyle"
                    master_root = self.root(master)
                    base = [pp.find(q("a","defRPr")) if pp is not None else None, body.find("a:lstStyle/"+size_style,NS), *layers,
                            master_root.find("p:txStyles/p:"+master_kind+"/"+size_style,NS) if master_root is not None else None,
                            defaults.find(size_style,NS) if defaults is not None else None]
                    for run in paragraph:
                        if run.tag not in (q("a","r"),q("a","fld")):
                            continue
                        text = run.findtext(q("a","t")) or ""
                        styles = [run.find(q("a","rPr")), *base]
                        groups = defaultdict(set)
                        for char in text:
                            if not char.isspace() and not unicodedata.category(char).startswith("C"):
                                groups[text_script(char)].add(char)
                        for script, chars in groups.items():
                            face = find_face(styles,script) or find_face(styles,"latin") or ("+mj-" if heading else "+mn-")+("ea" if script=="ea" else "lt")
                            face = self.resolve_theme(face,script,theme,element_value(styles,"lang","zh-CN"))
                            record(face,style_slot(styles),part,chars)
                if part.startswith("ppt/charts/"):
                    # Axis labels and cached series values can have formatting without text runs.
                    for prop in root.iter(q("a","defRPr")):
                        for script in ("latin","ea","cs"):
                            face = find_face([prop],script)
                            if face:
                                record(self.resolve_theme(face,script,theme,"zh-CN"),style_slot([prop]),part,[])
                    # For wholly theme-driven charts, include the referenced theme's Latin/EA minor faces.
                    if not list(root.iter(q("a","defRPr"))):
                        for script in ("latin","ea"):
                            record(self.resolve_theme("+mn-"+("ea" if script=="ea" else "lt"),script,theme,"zh-CN"),"regular",part,[])
        for part in sorted(self.parts):
            if not re.fullmatch(r"ppt/(slides|slideLayouts|slideMasters|notesSlides|charts|theme)/[^/]+\.xml",part):
                continue
            counts = Counter(e.get("typeface") for e in self.root(part).iter() if e.get("typeface"))
            if counts:
                declarations[part] = dict(counts)
        return used, declarations
