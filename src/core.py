#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
core.py —— Eazy Watermarker 核心引擎（EXIF 读取 / 机型归一化 / 版式渲染 / Logo 缓存 / 体积估算）

纯离线、零网络逻辑，被桌面版（gui.py）与命令行（cli.py）共同调用。
"""

from __future__ import annotations

import io
import re
from collections import OrderedDict
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

EXIF_IFD = 0x8769
ROMAN = {2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII"}

# ------------------------------------------------------------------ 品牌表

BRANDS = {
    "nikon":      dict(name="Nikon",      mark="Nikon",      track=0.02, style="sans"),
    "sony":       dict(name="Sony",       mark="SONY",       track=0.17, style="sans"),
    "canon":      dict(name="Canon",      mark="Canon",      track=0.02, style="serif"),
    "fujifilm":   dict(name="Fujifilm",   mark="FUJIFILM",   track=0.04, style="sans"),
    "panasonic":  dict(name="Lumix",      mark="LUMIX",      track=0.12, style="sans"),
    "om":         dict(name="OM System",  mark="OM SYSTEM",  track=0.10, style="sans"),
    "leica":      dict(name="Leica",      mark="LEICA",      track=0.10, style="serif"),
    "pentax":     dict(name="Pentax",     mark="PENTAX",     track=0.06, style="sans"),
    "ricoh":      dict(name="Ricoh",      mark="RICOH",      track=0.08, style="sans"),
    "hasselblad": dict(name="Hasselblad", mark="HASSELBLAD", track=0.06, style="sans"),
    "dji":        dict(name="DJI",        mark="DJI",        track=0.06, style="sans"),
    "sigma":      dict(name="Sigma",      mark="SIGMA",      track=0.06, style="sans"),
    "apple":      dict(name="iPhone",     mark="iPhone",     track=0.02, style="sans"),
    "google":     dict(name="Google",     mark="PIXEL",      track=0.10, style="sans"),
    "unknown":    dict(name="",           mark="",           track=0.0,  style="sans"),
}

BRAND_KEYS = [
    ("nikon", ("NIKON",)),
    ("sony", ("SONY", "ILCE", "ILME", "ILCA", "ZV-E")),
    ("canon", ("CANON",)),
    ("fujifilm", ("FUJI",)),
    ("panasonic", ("PANASONIC", "LUMIX", "DC-")),
    ("om", ("OLYMPUS", "OM DIGITAL", "OM SYSTEM")),
    ("leica", ("LEICA",)),
    ("pentax", ("PENTAX",)),
    ("ricoh", ("RICOH", "GR III", "GR IV")),
    ("hasselblad", ("HASSELBLAD",)),
    ("dji", ("DJI",)),
    ("sigma", ("SIGMA",)),
    ("apple", ("APPLE", "IPHONE")),
    ("google", ("GOOGLE", "PIXEL")),
]

# ------------------------------------------------------------------ 常见机型（下拉候选）

COMMON_MODELS = {
    "nikon": ["Z6III", "Z6II", "Z6", "Z7II", "Z7", "Z8", "Z9", "Z5II", "Z5",
              "Z50II", "Z50", "Zf", "Zfc", "D850", "D780", "D750", "D500"],
    "sony": ["α7C II", "α7CR", "α7C", "α7 IV", "α7R V", "α7S III", "α1 II", "α1",
             "α9 III", "α6700", "ZV-E1", "ZV-E10 II", "FX3", "FX30"],
    "canon": ["EOS R5", "EOS R5 Mark II", "EOS R6", "EOS R6 Mark II", "EOS R8",
              "EOS R50", "EOS R3", "EOS R1", "EOS 5D Mark IV"],
    "fujifilm": ["X-T5", "X-T50", "X-T4", "X-H2", "X-H2S", "X100VI", "X100V",
                 "X-S20", "X-M5", "X-Pro3", "GFX100 II", "GFX100S II"],
    "panasonic": ["S5 II", "S5 IIX", "S5", "S9", "S1R", "GH7", "GH6", "G9 II"],
    "om": ["OM-1", "OM-1 Mark II", "OM-5", "E-M1 Mark III"],
    "leica": ["Q3", "Q3 43", "M11", "M11-P", "SL3", "Q2"],
    "pentax": ["K-3 Mark III", "K-1 Mark II", "K70"],
    "ricoh": ["GR III", "GR IIIx", "GR III HDF", "GR IV"],
    "hasselblad": ["X2D 100C", "907X & CFV 100C"],
    "dji": ["Mavic 3 Pro", "Mavic 3", "Air 3S", "Air 3", "Mini 4 Pro"],
    "sigma": ["fp L", "fp"],
    "apple": ["iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 15 Pro", "iPhone 15"],
    "google": ["Pixel 9 Pro", "Pixel 9", "Pixel 8 Pro"],
}

# ------------------------------------------------------------------ 相框主题

THEMES = {
    "classic": {
        "label": "经典白框",
        "bg": "#FFFFFF",
        "color": "#141414",
        "sub_color": "#575757",
        "sub2_color": "#8F8F8F",
        "brand_color": "#1A1A1A",
        "divider_color": "#E6E6E3",
        "shadow_color": "#000000",
    },
    "dark": {
        "label": "暗夜黑框",
        "bg": "#111215",
        "color": "#F3F4F6",
        "sub_color": "#A3A7B0",
        "sub2_color": "#6E737D",
        "brand_color": "#ECEEF2",
        "divider_color": "#26282E",
        "shadow_color": "#000000",
    },
    "warm": {
        "label": "暖调相纸",
        "bg": "#F7F3EA",
        "color": "#1E1C18",
        "sub_color": "#635D53",
        "sub2_color": "#948E82",
        "brand_color": "#1E1C18",
        "divider_color": "#E5DEC9",
        "shadow_color": "#2B2418",
    },
    "slate": {
        "label": "冷灰画廊",
        "bg": "#EFF1F4",
        "color": "#17191D",
        "sub_color": "#575C66",
        "sub2_color": "#898F9B",
        "brand_color": "#17191D",
        "divider_color": "#DCDFE5",
        "shadow_color": "#0B0E14",
    },
}


def detect_brand(make: str, model: str) -> str:
    s = f"{make or ''} {model or ''}".upper()
    for key, keys in BRAND_KEYS:
        if any(k in s for k in keys):
            return key
    return "unknown"


# ------------------------------------------------------------------ 机型归一化

def _roman(n: int) -> str:
    return ROMAN.get(n, str(n))


def norm_model(brand: str, model: str) -> str:
    m = re.sub(r"\s+", " ", (model or "").strip())
    if not m:
        return ""

    if brand == "nikon":
        m = re.sub(r"(?i)^nikon( corporation)?\s*", "", m)
        m = re.sub(r"(?i)^Z\s+f$", "Zf", m)
        m = re.sub(
            r"(?i)^(Z\s*\d+)_(\d)$",
            lambda mo: re.sub(r"\s+", "", mo.group(1)) + _roman(int(mo.group(2))),
            m,
        )
        return m.strip()

    if brand == "sony":
        s = re.sub(r"(?i)^(ILCE|ILME|ILCA)-", "", m).strip()
        mo = re.fullmatch(r"(\d+)([A-Z]*)(?:M(\d))?", s)
        if mo:
            body, suffix, gen = mo.group(1), mo.group(2), mo.group(3)
            out = f"α{body}{suffix}"
            if gen:
                out += " " + _roman(int(gen))
            return out
        s = re.sub(r"(?i)M(\d)$", lambda mo: " " + _roman(int(mo.group(1))), s)
        return s

    if brand == "canon":
        m = re.sub(r"(?i)^canon\s*", "", m).strip()
        m = re.sub(r"(?i)\bmark\s*(II|III|IV|V)\b",
                   lambda mo: "Mark " + mo.group(1).upper(), m)
        m = re.sub(r"(?i)m(\d)$", lambda mo: " Mark " + _roman(int(mo.group(1))), m)
        return re.sub(r"\s+", " ", m).strip()

    if brand == "fujifilm":
        return re.sub(r"(?i)^fujifilm\s*", "", m).strip()

    if brand == "panasonic":
        m = re.sub(r"(?i)^DC-", "", m).strip()
        m = re.sub(r"(?i)M(\d)([A-Z]*)$",
                   lambda mo: " " + _roman(int(mo.group(1))) + mo.group(2).upper(), m)
        return m.strip()

    if brand == "om":
        m = re.sub(r"(?i)^(OLYMPUS|OM DIGITAL SOLUTIONS|OM SYSTEM)\s*", "", m).strip()
        m = re.sub(r"(?i)^OM-?\s*", "OM-", m)
        return re.sub(r"(?i)mark\s*(II|III|IV)",
                      lambda mo: "Mark " + mo.group(1).upper(), m).strip()

    if brand in ("leica", "pentax", "ricoh", "hasselblad", "dji", "sigma", "apple", "google"):
        return re.sub(
            r"(?i)^(LEICA CAMERA AG|LEICA|PENTAX|RICOH IMAGING|HASSELBLAD|DJI|SIGMA|APPLE|GOOGLE)\s*",
            "", m,
        ).strip()

    return m


# ------------------------------------------------------------------ EXIF

def _clean_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bytes):
        for enc in ("utf-8", "latin-1"):
            try:
                v = v.decode(enc)
                break
            except Exception:
                continue
        else:
            v = str(v)
    return str(v).replace("\x00", "").strip()


def _ratio(v) -> str:
    try:
        if isinstance(v, tuple) and len(v) == 2:
            if not v[1]:
                return ""
            f = v[0] / v[1]
        else:
            f = float(v)
    except Exception:
        return ""
    if f <= 0:
        return ""
    if f >= 1:
        return f"{f:g}s"
    return f"1/{round(1 / f):d}s"


def _num(v) -> float | None:
    try:
        if isinstance(v, tuple) and len(v) == 2:
            return None if not v[1] else v[0] / v[1]
        return float(v)
    except Exception:
        return None


def read_meta(im: Image.Image) -> dict:
    meta = dict(
        make="", model="", lens="", focal="", aperture="", shutter="", iso="",
        date="", brand="unknown", title="", lensline="", metaline="", raw_model="",
    )
    try:
        ex = im.getexif()
    except Exception:
        return meta
    if not ex:
        return meta

    meta["make"] = _clean_str(ex.get(0x010F))
    meta["raw_model"] = _clean_str(ex.get(0x0110))
    try:
        sub = ex.get_ifd(EXIF_IFD)
    except Exception:
        sub = {}

    def g(tag):
        v = sub.get(tag)
        if v in (None, ""):
            v = ex.get(tag)
        return v

    lens = _clean_str(g(0xA434))
    lens_make = _clean_str(g(0xA433))
    if lens and lens_make and not lens.lower().startswith(lens_make.lower()):
        # 部分相机镜头字段不含厂商前缀时仅保留干净的镜头名即可
        pass
    meta["lens"] = lens

    f = _num(g(0x920A))
    if f and f > 0:
        meta["focal"] = f"{round(f)}mm"
        f35 = _num(g(0xA405))
        if f35 and f35 > 0 and abs(f35 - f) > 0.6:
            meta["focal"] += f" ({round(f35)}mm)"

    fn = _num(g(0x829D))
    if fn and fn > 0:
        meta["aperture"] = f"f/{fn:g}"

    et = g(0x829A)
    if et:
        meta["shutter"] = _ratio(et)

    iso = g(0x8827)
    if iso:
        try:
            iso_val = iso[0] if isinstance(iso, (list, tuple)) else iso
            if int(iso_val) > 0:
                meta["iso"] = f"ISO{int(iso_val)}"
        except Exception:
            pass

    dto = _clean_str(g(0x9003) or g(0x0132))
    if re.match(r"^\d{4}:\d{2}:\d{2}", dto):
        dt = dto.replace(":", "-", 2)[:16]
        meta["date"] = re.sub(r"^(\d{4})-(\d{2})-(\d{2})[ T]", r"\1-\2-\3 ", dt)

    meta["brand"] = detect_brand(meta["make"], meta["raw_model"])
    return meta


# ------------------------------------------------------------------ 字体

SANS_BOLD = ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "bahnschrift.ttf",
             "msyhbd.ttc", "DejaVuSans-Bold.ttf"]
SANS_REG = ["segoeui.ttf", "arial.ttf", "bahnschrift.ttf", "msyh.ttc", "DejaVuSans.ttf"]
SERIF_BOLD = ["georgiab.ttf", "timesbd.ttf", "constanb.ttf", "DejaVuSerif-Bold.ttf",
              "arialbd.ttf"]
CJK_BOLD = ["msyhbd.ttc", "simhei.ttf", "seguisb.ttf", "DejaVuSans-Bold.ttf"]
CJK_REG = ["msyh.ttc", "simsun.ttc", "segoeui.ttf", "DejaVuSans.ttf"]

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _has_cjk(text: str) -> bool:
    return any(ord(c) > 0x2FFF for c in text)


def _font(names: list[str], size: int):
    key = (names[0], size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for n in names:
        try:
            f = ImageFont.truetype(n, size)
            _FONT_CACHE[key] = f
            return f
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def font_for(kind: str, size: int, style: str = "sans", text: str = ""):
    if text and _has_cjk(text):
        return _font(CJK_BOLD if kind == "bold" else CJK_REG, size)
    if style == "serif":
        return _font(SERIF_BOLD, size)
    return _font(SANS_BOLD if kind == "bold" else SANS_REG, size)


# ------------------------------------------------------------------ Logo 载入与缓存

_LOGO_BASE_CACHE: OrderedDict[tuple, Image.Image] = OrderedDict()
_LOGO_CACHE_MAX = 48


def _patch_svglib_clip():
    import svglib.svglib as svgmod
    if getattr(svgmod, "_clip_patched", False):
        return
    orig = svgmod._shape_to_pdf_path

    def safe(canvas, shape):
        try:
            if canvas.beginPath() is None:
                return None
        except Exception:
            return None
        try:
            return orig(canvas, shape)
        except Exception:
            return None

    svgmod._shape_to_pdf_path = safe
    svgmod._clip_patched = True


def _resolve_gradient_colors(text: str) -> dict[str, str]:
    """提取 SVG <linearGradient>/<radialGradient> 的代表色，避免全部被替换成纯白。"""
    grad_map: dict[str, str] = {}
    for m in re.finditer(
        r"<(?:linear|radial)Gradient\b[^>]*\bid=[\"']([^\"']+)[\"'][^>]*>(.*?)</(?:linear|radial)Gradient>",
        text, re.I | re.S,
    ):
        gid, body = m.group(1), m.group(2)
        stops = re.findall(r"stop-color\s*[:=]\s*[\"']?(#[0-9a-fA-F]{3,8}|[a-zA-Z]+)", body, re.I)
        if stops:
            # 取中间 stop 色（如 Nikon 射线高光为白、其他渐变保留主色调）
            grad_map[gid] = stops[len(stops) // 2]
    return grad_map


def render_svg(path, height_px: int, flatten_gradients: bool = False) -> Image.Image:
    from reportlab.graphics import renderPM
    from svglib.svglib import svg2rlg

    _patch_svglib_clip()
    raw = Path(path).read_bytes()

    if flatten_gradients:
        text = raw.decode("utf-8", errors="ignore")
        gmap = _resolve_gradient_colors(text)
        text = re.sub(
            r"url\(#([^)]+)\)",
            lambda m: gmap.get(m.group(1), "#FFFFFF"),
            text,
        )
        text = re.sub(r"<\?xml[^>]*\?>", "", text)
        src = io.StringIO(text)
    else:
        src = io.BytesIO(raw)

    # 屏蔽 svglib 在 Inkscape 90dpi SVG 上向 stdout 打印的提示信息
    with redirect_stdout(io.StringIO()):
        d = svg2rlg(src)

    if d is None or not d.width or not d.height:
        raise RuntimeError("SVG 解析失败")
    s = height_px / float(d.height)
    d.scale(s, s)
    d.width *= s
    d.height *= s
    buf = io.BytesIO()
    renderPM.drawToFile(d, buf, fmt="PNG", bg=0xFFFFFF)
    buf.seek(0)
    return Image.open(buf).convert("RGBA")


def _extract_logo_base(path: Path, work_h: int, seal: bool) -> Image.Image:
    """将 logo（SVG 或位图）解析为高分辨率裁剪基底：seal 为 RGB/RGBA，wordmark 为 alpha 蒙版。"""
    stat = path.stat()
    cache_key = (str(path.resolve()), stat.st_mtime_ns, work_h, seal)
    if cache_key in _LOGO_BASE_CACHE:
        _LOGO_BASE_CACHE.move_to_end(cache_key)
        return _LOGO_BASE_CACHE[cache_key]

    if path.suffix.lower() == ".svg":
        im = render_svg(path, work_h, flatten_gradients=seal)
    else:
        im = Image.open(path).convert("RGBA")
        if im.height != work_h:
            im = im.resize(
                (max(1, round(im.width * work_h / im.height)), work_h),
                Image.LANCZOS,
            )

    if seal:
        if im.mode == "RGBA":
            # 若原图自带有效透明通道（如透明底 PNG），保留透明通道并裁剪外框
            alpha = im.getchannel("A")
            extrema = alpha.getextrema()
            if extrema and extrema[0] < 250:
                bb = alpha.point(lambda v: 255 if v > 8 else 0).getbbox()
                base = im.crop(bb) if bb else im
            else:
                rgb = im.convert("RGB")
                mask = rgb.convert("L").point(lambda v: 255 if v < 250 else 0)
                bb = mask.getbbox()
                base = (rgb.crop(bb) if bb else rgb).convert("RGBA")
        else:
            rgb = im.convert("RGB")
            mask = rgb.convert("L").point(lambda v: 255 if v < 250 else 0)
            bb = mask.getbbox()
            base = (rgb.crop(bb) if bb else rgb).convert("RGBA")
    else:
        # 抠白底 → 透明：按“离白有多远”计算覆盖度（彩色字标也能均匀转单色）
        if im.mode == "RGBA":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.getchannel("A"))
            rgb = bg
        else:
            rgb = im.convert("RGB")
        r, g, b = rgb.split()
        inv = [ch.point(lambda v: 255 - v) for ch in (r, g, b)]
        far = ImageChops.lighter(ImageChops.lighter(inv[0], inv[1]), inv[2])
        alpha = far.point(
            lambda v: 0 if v < 6 else (255 if v > 150 else int((v - 6) * 255 / 144))
        )
        bb = alpha.getbbox()
        if bb:
            alpha = alpha.crop(bb)
        base = alpha  # L mode alpha mask

    _LOGO_BASE_CACHE[cache_key] = base
    while len(_LOGO_BASE_CACHE) > _LOGO_CACHE_MAX:
        _LOGO_BASE_CACHE.popitem(last=False)
    return base


def tint_wordmark(logo_img: Image.Image, color: str) -> Image.Image:
    """将单色字标蒙版/RGBA 着色为指定前景色。"""
    alpha = logo_img.getchannel("A") if logo_img.mode == "RGBA" else logo_img.convert("L")
    solid = Image.new("RGBA", logo_img.size, color)
    solid.putalpha(alpha)
    return solid


def load_logo(path: Path, height_px: int, color: str = "#1a1a1a",
              seal: bool = False) -> Image.Image:
    """返回高度为 height_px 的 logo。seal=True 表示保留原色；False 为单色透明字标。"""
    path = Path(path)
    # 基底统一缓存到 720px，拖动滑块与批量导出无需反复解析 SVG
    work_h = max(720, height_px * 2) if height_px > 360 else 720
    base = _extract_logo_base(path, work_h, seal)

    target_w = max(1, round(base.width * height_px / base.height))
    if seal:
        return base.resize((target_w, height_px), Image.LANCZOS).convert("RGBA")

    alpha_resized = base.resize((target_w, height_px), Image.LANCZOS)
    solid = Image.new("RGBA", (target_w, height_px), color)
    solid.putalpha(alpha_resized)
    return solid


def find_logo(logo_dir: Path, brand: str):
    """按品牌找 logo，返回 (path, is_seal) 或 (None, False)。"""
    if not logo_dir or not Path(logo_dir).is_dir():
        return None, False
    d = Path(logo_dir)
    for name, seal in (
        (f"{brand}-seal.svg", True),
        (f"{brand}-seal.png", True),
        (f"{brand}-wordmark.png", False),
        (f"{brand}-wordmark.svg", False),
        (f"{brand}-logo.png", False),
        (f"{brand}-logo.svg", False),
        (f"{brand}.png", False),
        (f"{brand}.svg", True),
        (f"{brand}.jpg", False),
        (f"{brand}.webp", False),
    ):
        p = d / name
        if p.exists():
            return p, seal
    return None, False


# ------------------------------------------------------------------ 排版

@dataclass
class Options:
    border: float = 0.035        # 白边（占短边）
    scale: float = 1.0           # 文字整体缩放
    template: str = "{focal} · {aperture} · {shutter} · {iso}"
    show_date: bool = True
    show_lens: bool = True
    show_meta: bool = True
    show_brand: bool = True
    seal_scale: float = 1.5      # 色标高度 = 文字块高度 × 该值
    logo_scale: float = 0.52     # 字标高度 = 文字块高度 × 该值
    theme: str = "classic"       # classic / dark / warm / slate
    radius: float = 0.0          # 内图圆角（占短边，建议 0.0 ~ 0.025）
    shadow: float = 0.0          # 内图投影强度（0.0 ~ 1.0）
    divider: bool = False        # 底部信息区上方极细分割线
    bg_color: str = ""
    color: str = "#141414"
    sub_color: str = "#575757"
    sub2_color: str = "#8f8f8f"
    brand_color: str = "#1a1a1a"
    model_override: str = ""
    lens_override: str = ""


def resolve_palette(opts: Options) -> dict:
    """结合预设主题与显式颜色覆盖，解析实际绘制色板。"""
    pal = dict(THEMES.get(opts.theme, THEMES["classic"]))
    if opts.bg_color:
        pal["bg"] = opts.bg_color
    if opts.color and (opts.color.lower() != "#141414" or opts.theme == "classic"):
        pal["color"] = opts.color
    if opts.sub_color and (opts.sub_color.lower() != "#575757" or opts.theme == "classic"):
        pal["sub_color"] = opts.sub_color
    if opts.sub2_color and (opts.sub2_color.lower() != "#8f8f8f" or opts.theme == "classic"):
        pal["sub2_color"] = opts.sub2_color
    if opts.brand_color and (opts.brand_color.lower() != "#1a1a1a" or opts.theme == "classic"):
        pal["brand_color"] = opts.brand_color
    return pal


def put(d, xy, s, font, fill, tracking=0.0):
    bb = d.textbbox((0, 0), s, font=font)
    x, y = xy[0] - bb[0], xy[1] - bb[1]
    if tracking:
        cx = x
        for ch in s:
            d.text((cx, y), ch, font=font, fill=fill)
            cx += d.textlength(ch, font=font) + tracking
    else:
        d.text((x, y), s, font=font, fill=fill)


def text_w(d, s, font, tracking=0.0):
    if not s:
        return 0
    if not tracking:
        return d.textlength(s, font=font)
    return sum(d.textlength(c, font=font) for c in s) + tracking * (len(s) - 1)


def _rounded_mask(w: int, h: int, radius_px: int) -> Image.Image:
    """用 4 倍超采样生成圆角矩形蒙版（仅绘制圆角区域，速度快且边缘平滑）。"""
    r = min(radius_px, w // 2, h // 2)
    mask = Image.new("L", (w, h), 255)
    if r <= 0:
        return mask
    ss = 4
    sr = r * ss
    corner = Image.new("L", (sr * 2, sr * 2), 0)
    cd = ImageDraw.Draw(corner)
    cd.ellipse((0, 0, sr * 2 - 1, sr * 2 - 1), fill=255)
    corner = corner.resize((r * 2, r * 2), Image.LANCZOS)
    tl = corner.crop((0, 0, r, r))
    tr = corner.crop((r, 0, r * 2, r))
    bl = corner.crop((0, r, r, r * 2))
    br = corner.crop((r, r, r * 2, r * 2))
    mask.paste(tl, (0, 0))
    mask.paste(tr, (w - r, 0))
    mask.paste(bl, (0, h - r))
    mask.paste(br, (w - r, h - r))
    return mask


def _paste_photo_with_fx(canvas: Image.Image, im: Image.Image, margin: int,
                         short: int, opts: Options, pal: dict):
    """将照片贴到画布，并按短边比例施加可选圆角与画廊柔影。"""
    W, H = im.size
    r_px = max(0, int(round(short * opts.radius))) if opts.radius > 0 else 0

    if opts.shadow > 0:
        strength = min(1.0, max(0.0, opts.shadow))
        # 在降采样画布上计算高斯柔影再放大贴合，大图也能毫秒级完成
        max_dim = 700
        scale = min(1.0, max_dim / max(canvas.width, canvas.height))
        sw = max(8, round(canvas.width * scale))
        sh = max(8, round(canvas.height * scale))
        sm = round(margin * scale)
        spw = max(4, round(W * scale))
        sph = max(4, round(H * scale))
        dy = max(1, round(short * 0.005 * strength * scale))
        blur = max(1.0, short * 0.014 * strength * scale)
        sr = round(r_px * scale)

        sh_mask = Image.new("L", (sw, sh), 0)
        sd = ImageDraw.Draw(sh_mask)
        if sr > 1:
            sd.rounded_rectangle((sm, sm + dy, sm + spw, sm + dy + sph), radius=sr, fill=255)
        else:
            sd.rectangle((sm, sm + dy, sm + spw, sm + dy + sph), fill=255)
        sh_mask = sh_mask.filter(ImageFilter.GaussianBlur(blur))
        alpha_val = int(round(56 * strength))
        sh_mask = sh_mask.point(lambda v: (v * alpha_val) // 255)
        if sh_mask.size != canvas.size:
            sh_mask = sh_mask.resize(canvas.size, Image.BILINEAR)
        shadow_layer = Image.new("RGB", canvas.size, pal["shadow_color"])
        canvas.paste(shadow_layer, (0, 0), sh_mask)

    if r_px > 1:
        mask = _rounded_mask(W, H, r_px)
        canvas.paste(im, (margin, margin), mask)
    else:
        canvas.paste(im, (margin, margin))


def render(im: Image.Image, meta: dict, opts: Options, logo_img: Image.Image | None = None,
           logo_is_seal: bool = False) -> Image.Image:
    """im 需已转置、RGB。返回加了相框与徽章的新图（排版顺序：机型 → 镜头 → 参数 → 标识）。"""
    brand_key = meta.get("brand", "unknown")
    b = BRANDS.get(brand_key, BRANDS["unknown"])
    pal = resolve_palette(opts)

    if opts.model_override.strip():
        model = opts.model_override.strip()
    else:
        model = norm_model(brand_key, meta.get("raw_model", "")) or meta.get("raw_model", "")
    model = model or "Unknown"
    title = model if (b["name"] and model.lower().startswith(b["name"].lower())) else f"{b['name']} {model}".strip()

    lensline = "" if not opts.show_lens else (opts.lens_override.strip() or meta.get("lens", ""))
    params = re.sub(
        r"\{([a-zA-Z0-9_]+)\}",
        lambda m: str(meta.get(m.group(1), "")),
        opts.template,
    ).strip()
    params = re.sub(r"\s*·\s*(·\s*)+", " · ", params).strip(" ·")
    if not opts.show_meta:
        params = ""
    metaline = " · ".join(x for x in (params, meta.get("date", "") if opts.show_date else "") if x)

    W, H = im.size
    short = min(W, H)
    margin = max(6, int(round(short * opts.border)))

    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    ts = max(10, int(round(short * 0.021 * opts.scale)))

    def measure(size):
        f1 = font_for("bold", size, "sans", title)
        f2 = font_for("reg", max(8, int(round(size * 0.62))), "sans", lensline)
        f3 = font_for("reg", max(8, int(round(size * 0.55))), "sans", metaline)
        w = max(
            text_w(probe, title, f1),
            text_w(probe, lensline, f2) if lensline else 0,
            text_w(probe, metaline, f3) if metaline else 0,
        )
        return f1, f2, f3, w

    while ts > 9:
        f1, f2, f3, left_w = measure(ts)
        fs = font_for("bold", max(10, int(round(ts * 1.12))), b["style"], b["mark"])
        mark_w = text_w(probe, b["mark"], fs, b["track"] * ts) if (b["mark"] and opts.show_brand) else 0
        if logo_img is not None and opts.show_brand:
            # 预估图形标志大致占位宽度（最高不超过 0.45 * W）
            est_h = max(8, ts * 2.2 * (opts.seal_scale if logo_is_seal else opts.logo_scale))
            est_w = min(W * 0.45, est_h * (logo_img.width / max(1, logo_img.height)))
            right_w = est_w
        else:
            right_w = mark_w
        if left_w + right_w + ts * 1.8 <= W or not opts.show_brand:
            break
        ts = int(ts * 0.94)

    f1, f2, f3, left_w = measure(ts)
    b1 = probe.textbbox((0, 0), title, font=f1)
    h1 = b1[3] - b1[1]
    h2 = h3 = 0
    if lensline:
        bb = probe.textbbox((0, 0), lensline, font=f2)
        h2 = bb[3] - bb[1]
    if metaline:
        bb = probe.textbbox((0, 0), metaline, font=f3)
        h3 = bb[3] - bb[1]
    gap = int(round(ts * 0.50))
    block_h = h1 + (gap + h2 if lensline else 0) + (gap + h3 if metaline else 0)

    pad_top = int(round(margin * 0.95))
    pad_bottom = int(round(margin * 1.15))

    active_logo = None
    if logo_img is not None and opts.show_brand:
        sc = opts.seal_scale if logo_is_seal else opts.logo_scale
        ref_h = max(block_h, int(round(ts * 1.65)))
        target_h = max(8, int(round(ref_h * sc)))
        target_w = max(1, round(logo_img.width * target_h / logo_img.height))
        max_w = int(W * 0.45)  # 超宽字标（如哈苏）限宽，防止溢出画面
        if target_w > max_w:
            target_h = max(8, round(target_h * max_w / target_w))
            target_w = max_w
        active_logo = logo_img.resize((target_w, target_h), Image.LANCZOS)
        if not logo_is_seal:
            active_logo = tint_wordmark(active_logo, pal["brand_color"])

    inner_h = max(block_h, active_logo.height if active_logo is not None else 0)
    band = pad_top + inner_h + pad_bottom

    canvas = Image.new("RGB", (W + margin * 2, H + margin + band), pal["bg"])
    _paste_photo_with_fx(canvas, im, margin, short, opts, pal)
    d = ImageDraw.Draw(canvas)

    band_top = margin + H + pad_top
    if opts.divider:
        line_h = max(1, int(round(short * 0.0012)))
        line_y = margin + H + max(2, int(round(pad_top * 0.48)))
        d.rectangle((margin, line_y, margin + W, line_y + line_h - 1), fill=pal["divider_color"])

    x = margin
    y = band_top + (inner_h - block_h) // 2

    put(d, (x, y), title, f1, pal["color"])
    y += h1
    if lensline:
        y += gap
        put(d, (x, y), lensline, f2, pal["sub_color"])
        y += h2
    if metaline:
        y += gap
        put(d, (x, y), metaline, f3, pal["sub2_color"])

    if active_logo is not None:
        canvas.paste(
            active_logo,
            (margin + W - active_logo.width, band_top + (inner_h - active_logo.height) // 2),
            active_logo,
        )
    elif b["mark"] and opts.show_brand:
        fs = font_for("bold", max(10, int(round(ts * 1.12))), b["style"], b["mark"])
        mw = text_w(d, b["mark"], fs, b["track"] * ts)
        bb = d.textbbox((0, 0), b["mark"], font=fs)
        mh = bb[3] - bb[1]
        put(
            d,
            (margin + W - mw, band_top + (inner_h - mh) // 2),
            b["mark"],
            fs,
            pal["brand_color"],
            b["track"] * ts,
        )
    return canvas


# ------------------------------------------------------------------ 工具

def load_image_with_meta(path) -> tuple[Image.Image, dict]:
    """一次打开并读取 EXIF 与转置后的 RGB 图像。"""
    with Image.open(path) as im:
        meta = read_meta(im)
        im = ImageOps.exif_transpose(im)
        if im.mode != "RGB":
            im = im.convert("RGB")
    return im, meta


def load_image(path) -> Image.Image:
    im, _ = load_image_with_meta(path)
    return im


def estimate_kb(im: Image.Image, quality: int, border: float = 0.035, fmt: str = "JPEG") -> float:
    """用中心裁块按面积换算估算输出体积（KB）。"""
    w, h = im.size
    side = min(1000, min(w, h))
    left = (w - side) // 2
    top = (h - side) // 2
    crop = im.crop((left, top, left + side, top + side))
    buf = io.BytesIO()
    fmt_u = fmt.upper()
    if fmt_u == "PNG":
        crop.save(buf, "PNG", optimize=True)
    elif fmt_u == "WEBP":
        crop.save(buf, "WEBP", quality=int(quality))
    else:
        crop.save(buf, "JPEG", quality=int(quality), subsampling=0, optimize=True)
    per_px = buf.tell() / max(1, side * side)
    short = min(w, h)
    m = short * max(0.003, border)
    # 估算白边与底栏带来的总面积（底栏约为 3.2 倍边距）
    total_area = (w + 2 * m) * (h + m + m * 3.2)
    return per_px * total_area / 1024


def save_image(im: Image.Image, dst: Path, quality: int = 92, fmt: str = "JPEG"):
    fmt_u = fmt.upper()
    if fmt_u == "PNG":
        im.save(dst, "PNG", optimize=True)
    elif fmt_u == "WEBP":
        im.save(dst, "WEBP", quality=int(quality), method=4)
    else:
        im.save(dst, "JPEG", quality=int(quality), subsampling=0, optimize=True, progressive=True)


def save_jpeg(im: Image.Image, dst: Path, quality: int):
    save_image(im, dst, quality, "JPEG")
