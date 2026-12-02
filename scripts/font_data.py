"""Static font catalog and the uncompressed EOT container used in PPTX font parts."""
import hashlib
import io
import json
import struct
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
sys.path.insert(0, str(ROOT / "assets" / "vendor" / "fonttools-4.69.1-py3-none-any.whl"))
from fontTools.ttLib import TTFont


@lru_cache
def catalog():
    return json.loads((FONTS / "catalog.json").read_text(encoding="utf-8"))["faces"]


def font_names(font, idx):
    return {n.toUnicode() for n in font["name"].names if n.nameID == idx}


def office_face(family, weight=400, italic=False):
    """Translate a CSS family and weight to the Office family + style-linked flags."""
    family = family.strip(" \"'")
    if isinstance(weight, str):
        css_weights = {"normal": 400, "bold": 700, "bolder": 700, "lighter": 300}
        weight = css_weights.get(weight.casefold(), weight)
    weight = int(weight)
    key = family.casefold()
    # An explicit legacy face such as "... Heavy" already specifies its weight.
    matched = [f for f in catalog() if key in {s.casefold() for s in f["aliases"]}]
    if not matched:
        return family, weight >= 600, bool(italic)
    face = min(matched, key=lambda f: abs(f["weight"] - weight))
    # Smiley Sans Oblique's design is inclined in its regular Office slot.
    return face["office"], face["slot"] in ("bold", "boldItalic"), bool(italic and face["family"] != "Smiley Sans Oblique")


@lru_cache
def binary_face(path):
    raw = Path(path).read_bytes()
    return raw, TTFont(io.BytesIO(raw), lazy=True)


def load_face(face):
    raw, font = binary_face(FONTS / face["file"])
    if hashlib.sha256(raw).hexdigest() != face["sha256"]:
        raise ValueError(f"字库文件校验失败：{face['file']}")
    flags = font["OS/2"].fsType
    if flags & (0x2 | 0x4 | 0x200):
        raise ValueError(f"字库文件不允许可编辑的轮廓嵌入：{face['file']} ({flags:#06x})")
    return raw, font


@lru_cache(maxsize=6)
def subset_binary(file, characters):
    from fontTools import subset
    raw, _ = binary_face(FONTS / file)
    font = TTFont(io.BytesIO(raw), recalcTimestamp=False)
    if font["OS/2"].fsType & 0x100:
        raise ValueError(f"字体禁止子集化：{file}")
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.layout_features = ["*"]
    builder = subset.Subsetter(options=options)
    builder.populate(text=characters + " ")
    builder.subset(font)
    data = io.BytesIO()
    font.save(data)
    return data.getvalue()


def wrap_eot(face, raw, font):
    """EOT 2.1 without compression or XOR, followed by the original full sfnt."""
    header = bytearray(82)
    metrics = font["OS/2"]
    struct.pack_into("<III", header, 4, len(raw), 0x00020001, 0)
    os2 = font.getTableData("OS/2")
    header[16:26] = os2[32:42]
    struct.pack_into("<BBIHH", header, 26, 1, int(bool(metrics.fsSelection & 1)),
                     metrics.usWeightClass, metrics.fsType, 0x504C)
    struct.pack_into("<4I", header, 36, *struct.unpack_from(">4I", os2, 42))
    if metrics.version >= 1:
        struct.pack_into("<2I", header, 52, *struct.unpack_from(">2I", os2, 78))
    struct.pack_into("<I", header, 60, font["head"].checkSumAdjustment)
    for idx in (1, 2, 5, 4):
        record = font["name"].getName(idx, 3, 1, 1033) or font["name"].getName(idx, 3, 10, 1033)
        name = record.toUnicode() if record else font["name"].getDebugName(idx)
        value = name.encode("utf-16le")
        header.extend(struct.pack("<H", len(value)) + value + b"\0\0")
    header.extend(b"\0\0")  # Empty RootString
    struct.pack_into("<I", header, 0, len(header) + len(raw))
    return bytes(header) + raw


def unpack_eot(data):
    if data[:4] in (b"OTTO", b"\x00\x01\x00\x00"):
        return data
    if len(data) < 82 or struct.unpack_from("<H", data, 34)[0] != 0x504C:
        raise ValueError("无法辨识嵌入字体格式")
    total, size, version, flags = struct.unpack_from("<4I", data)
    if total != len(data) or not 0 < size <= total - 82:
        raise ValueError("嵌入字体长度无效")
    if flags or data[-size:][:4] not in (b"OTTO", b"\x00\x01\x00\x00"):
        raise ValueError("嵌入字体采用另一种编码，无法用原始字形核验")
    return data[-size:]
