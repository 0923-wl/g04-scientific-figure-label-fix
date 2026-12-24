#!/usr/bin/env python3
"""Deterministic, pixel-preserving scientific figure label editor.

Only the rectangles declared in ``edit_plan.json`` are ever modified; every other
pixel of the original figure is copied verbatim.  This guarantees that axes,
arrows, colour mappings, legends and all non-target graphic relationships stay
identical while text is corrected, expanded, bilingualised or deleted.

Dependencies: Python 3 standard library + Pillow + NumPy (OpenCV optional).
No network access, no generative model, no credentials required.
"""

from __future__ import annotations

import argparse
import functools
import glob
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# --------------------------------------------------------------------------- #
# Font discovery
# --------------------------------------------------------------------------- #

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")

FONT_CANDIDATES_CJK = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/truetype/arphic/uming.ttc",
    "/usr/local/share/fonts/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "C:/Windows/Fonts/SimsunExtG.ttf",
]

FONT_CANDIDATES_LATIN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/calibri.ttf",
]

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


@functools.lru_cache(maxsize=32)
def discover_fonts(extra_dirs: tuple[str, ...] = ()) -> list[str]:
    found: list[str] = []
    roots = [
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        "/opt/fonts",
        "C:/Windows/Fonts",
        os.path.expanduser("~/.fonts"),
        os.path.expanduser("~/.local/share/fonts"),
    ] + list(extra_dirs or [])
    for root in roots:
        if not os.path.isdir(root):
            continue
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            found.extend(glob.glob(os.path.join(root, "**", ext), recursive=True))
    priority = FONT_CANDIDATES_CJK + FONT_CANDIDATES_LATIN
    ordered = [p for p in priority if os.path.isfile(p)]
    rest = [p for p in found if p not in ordered]
    return ordered + sorted(rest)


def pick_font(text: str, bold: bool = False, font_rules: dict | None = None,
              extra_dirs: list[str] | None = None) -> str | None:
    rules = font_rules or {}
    explicit = rules.get("font_path") or rules.get("font_file")
    if explicit and os.path.isfile(str(explicit)):
        return str(explicit)
    rule_dirs = tuple(rules.get("font_dirs") or ())
    candidates = discover_fonts(tuple(extra_dirs or ()) + rule_dirs)
    need_cjk = bool(CJK_RE.search(text))
    family = str(rules.get("font_family") or rules.get("family") or "").lower()
    zh_family = str(rules.get("zh_font") or rules.get("cjk_font") or "").lower()
    en_family = str(rules.get("en_font") or rules.get("latin_font") or "").lower()

    def score(path: str) -> tuple[int, int]:
        p = path.lower()
        s = 0
        if need_cjk:
            if any(k in p for k in ("noto", "cjk", "wqy", "msyh", "simhei", "simsun", "droid", "arphic", "sourcehan")):
                s += 30
            if zh_family and zh_family in p:
                s += 50
        else:
            if any(k in p for k in ("dejavu", "liberation", "arial", "segoe", "calibri", "free")):
                s += 20
            if en_family and en_family in p:
                s += 50
        if family and family in p:
            s += 40
        if bold and any(k in p for k in ("bold", "bd", "heavy", "black")):
            s += 25
        if not bold and any(k in p for k in ("bold", "bd", "heavy", "black")):
            s -= 10
        if "italic" in p or "oblique" in p:
            s -= 20
        return (s, -len(p))

    ranked = sorted(candidates, key=score, reverse=True)
    for path in ranked:
        if need_cjk and not (any(k in path.lower() for k in (
                "noto", "cjk", "wqy", "msyh", "simhei", "simsun", "droid", "arphic", "sourcehan", "uming", "ukai"))
                or score(path)[0] >= 50):
            continue
        try:
            ImageFont.truetype(path, 20)
            return path
        except Exception:
            continue
    return ranked[0] if ranked else None


def load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(6, int(size))
    if path:
        key = (path, size)
        if key not in _FONT_CACHE:
            try:
                _FONT_CACHE[key] = ImageFont.truetype(path, size)
            except Exception:
                _FONT_CACHE[key] = ImageFont.load_default()
        return _FONT_CACHE[key]
    return ImageFont.load_default()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def parse_color(value: Any, default: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int]:
    if value is None:
        return default
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(int(round(float(v))) for v in value[:3])
    s = str(value).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return default


def norm_box(box: Any, width: int, height: int) -> tuple[int, int, int, int]:
    if isinstance(box, dict):
        if "bbox" in box:
            return norm_box(box["bbox"], width, height)
        if all(k in box for k in ("x", "y", "w", "h")):
            x, y, w, h = (float(box[k]) for k in ("x", "y", "w", "h"))
            box = [x, y, x + w, y + h]
        elif all(k in box for k in ("x1", "y1", "x2", "y2")):
            box = [float(box[k]) for k in ("x1", "y1", "x2", "y2")]
        else:
            raise ValueError(f"Unsupported box dict: {box}")
    vals = [float(v) for v in box]
    if len(vals) != 4:
        raise ValueError(f"Box must have 4 values: {box}")
    x1, y1, x2, y2 = vals
    if max(abs(v) for v in vals) <= 1.5:  # normalized coordinates
        x1, x2 = x1 * width, x2 * width
        y1, y2 = y1 * height, y2 * height
    x1, y1, x2, y2 = sorted([int(round(x1)), int(round(x2))])[0], sorted([int(round(y1)), int(round(y2))])[0], \
        sorted([int(round(x1)), int(round(x2))])[1], sorted([int(round(y1)), int(round(y2))])[1]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(width, x2), min(height, y2)
    if x2 - x1 < 2 or y2 - y1 < 2:
        raise ValueError(f"Degenerate box after clamping: {(x1, y1, x2, y2)}")
    return x1, y1, x2, y2


def border_stats(arr: np.ndarray, ring: int = 3) -> dict[str, Any]:
    h, w, _ = arr.shape
    ring = max(1, min(ring, h // 4, w // 4))
    top = arr[:ring, :, :].reshape(-1, 3)
    bottom = arr[-ring:, :, :].reshape(-1, 3)
    left = arr[:, :ring, :].reshape(-1, 3)
    right = arr[:, -ring:, :].reshape(-1, 3)
    ring_all = np.vstack([top, bottom, left, right]).astype(np.float32)
    med = np.median(ring_all, axis=0)
    std = float(np.mean(np.std(ring_all, axis=0)))
    return {
        "median": med,
        "std": std,
        "top": np.median(top, axis=0).astype(np.float32),
        "bottom": np.median(bottom, axis=0).astype(np.float32),
        "left": np.median(left, axis=0).astype(np.float32),
        "right": np.median(right, axis=0).astype(np.float32),
    }


def dilate(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    if radius <= 0:
        return mask
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx * dx + dy * dy > radius * radius + 0.5:
                continue
            ys0, ys1 = max(0, -dy), min(h, h - dy)
            xs0, xs1 = max(0, -dx), min(w, w - dx)
            out[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx] |= mask[ys0:ys1, xs0:xs1]
    return out


def build_text_mask(arr: np.ndarray, stats: dict, mode: str = "contrast",
                    threshold: float | None = None) -> np.ndarray:
    """Return boolean mask of glyph pixels (excluding a 1-2 px frame ring)."""
    h, w, _ = arr.shape
    bg = stats["median"]
    dist = np.linalg.norm(arr.astype(np.float32) - bg[None, None, :], axis=2)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    bg_lum = float(0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2])
    if threshold is None:
        threshold = max(22.0, min(90.0, 2.2 * stats["std"] + 20.0))
    if mode == "dark":
        mask = (bg_lum - lum) > max(18.0, threshold * 0.7)
    elif mode == "light":
        mask = (lum - bg_lum) > max(18.0, threshold * 0.7)
    elif mode == "rect":
        mask = np.ones((h, w), dtype=bool)
    else:  # contrast
        mask = dist > threshold
        if bg_lum > 140:
            mask |= (bg_lum - lum) > max(20.0, threshold * 0.65)
        else:
            mask |= (lum - bg_lum) > max(20.0, threshold * 0.65)
    # Protect outer frame/arrow lines: never erase the 2 px border of the box
    guard = 2 if min(h, w) > 16 else 0
    if guard:
        mask[:guard, :] = False
        mask[-guard:, :] = False
        mask[:, :guard] = False
        mask[:, -guard:] = False
    return dilate(mask, 1)


def erase_text(arr: np.ndarray, stats: dict, mask: np.ndarray,
               strategy: str = "auto", custom_bg: Any = None) -> np.ndarray:
    out = arr.copy().astype(np.float32)
    h, w, _ = arr.shape
    if custom_bg is not None and str(custom_bg).lower() != "auto":
        if str(custom_bg).lower() == "inpaint":
            strategy = "inpaint"
        else:
            out[mask] = np.array(parse_color(custom_bg, tuple(stats["median"])), dtype=np.float32)
            return np.clip(out, 0, 255).astype(np.uint8)
    if strategy == "fill" or (strategy == "auto" and stats["std"] < 14.0):
        bg = stats["median"]
        if stats["std"] < 14.0:
            out[mask] = bg
        else:
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            ty = yy / max(1, h - 1)
            tx = xx / max(1, w - 1)
            top = stats["top"][None, None, :]
            bot = stats["bottom"][None, None, :]
            lef = stats["left"][None, None, :]
            rig = stats["right"][None, None, :]
            horiz = (1 - tx)[:, :, None] * lef + tx[:, :, None] * rig
            vert = (1 - ty)[:, :, None] * top + ty[:, :, None] * bot
            blended = 0.5 * (horiz + vert)
            out[mask] = blended[mask]
        return np.clip(out, 0, 255).astype(np.uint8)

    if strategy == "inpaint":
        try:
            import cv2  # type: ignore
            bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            res = cv2.inpaint(bgr, (mask.astype(np.uint8) * 255), 3, cv2.INPAINT_TELEA)
            return cv2.cvtColor(res, cv2.COLOR_BGR2RGB)
        except Exception:
            pass  # fall through to pure-numpy diffusion

    # Pure-numpy diffusion inpainting (Laplacian relaxation)
    known = ~mask
    for _ in range(90):
        padded = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
        neigh = (padded[:-2, 1:-1] + padded[2:, 1:-1] +
                 padded[1:-1, :-2] + padded[1:-1, 2:]) / 4.0
        out[mask] = neigh[mask]
        out[known] = arr[known]
    return np.clip(out, 0, 255).astype(np.uint8)


def estimate_text_color(arr: np.ndarray, mask: np.ndarray,
                        stats: dict) -> tuple[int, int, int]:
    if not mask.any():
        return (0, 0, 0) if float(stats["median"].mean()) > 128 else (255, 255, 255)
    pts = arr[mask].astype(np.float32)
    lum = 0.299 * pts[:, 0] + 0.587 * pts[:, 1] + 0.114 * pts[:, 2]
    bg_lum = float(0.299 * stats["median"][0] + 0.587 * stats["median"][1] + 0.114 * stats["median"][2])
    # Pick the most saturated/darkest 20% of text pixels (core glyph colour)
    score = np.linalg.norm(pts - stats["median"][None, :], axis=1)
    k = max(1, int(0.2 * len(pts)))
    core = pts[np.argsort(score)[-k:]]
    col = tuple(int(round(v)) for v in np.median(core, axis=0))
    if bg_lum > 150 and sum(col) / 3 > 140:
        return (0, 0, 0)
    if bg_lum < 90 and sum(col) / 3 < 110:
        return (255, 255, 255)
    return col


def wrap_line(text: str, font: ImageFont.FreeTypeFont, max_width: int,
              cjk: bool = False) -> list[str]:
    """Wrap without ever dropping characters; break at spaces for Latin."""
    text = text.replace("\r", "")
    if not text.strip():
        return [""]
    if max_width <= 10:
        return [text]
    # Preserve explicit newlines
    out: list[str] = []
    for para in text.split("\n"):
        if not para:
            out.append("")
            continue
        if font.getlength(para) <= max_width:
            out.append(para)
            continue
        # Tokenise: for CJK allow character breaks; for Latin keep words together
        tokens: list[str] = []
        if cjk:
            buf = ""
            for ch in para:
                if ch.isascii() and (ch.isalnum() or ch in "⁻¹²³°±×/→-_."):
                    buf += ch
                else:
                    if buf:
                        tokens.append(buf)
                        buf = ""
                    tokens.append(ch)
            if buf:
                tokens.append(buf)
        else:
            tokens = re.findall(r"\S+\s*", para)
        cur = ""
        for tok in tokens:
            cand = cur + tok
            if font.getlength(cand.rstrip()) <= max_width or not cur:
                cur = cand
            else:
                out.append(cur.rstrip())
                cur = tok.lstrip()
        if cur.strip():
            out.append(cur.rstrip())
    return out


def layout_lines(spec_lines: list[str], font: ImageFont.FreeTypeFont,
                 max_width: int, cjk: bool) -> list[str]:
    lines: list[str] = []
    for ln in spec_lines:
        lines.extend(wrap_line(ln, font, max_width, cjk=cjk))
    return lines


def render_text_lines(canvas: Image.Image, box: tuple[int, int, int, int],
                      lines: list[str], font_path: str | None, size: int,
                      color: tuple[int, int, int], align: str, valign: str,
                      pad: tuple[int, int, int, int], line_spacing: float) -> dict:
    x1, y1, x2, y2 = box
    pl, pt, pr, pb = pad
    avail_w = max(4, (x2 - x1) - pl - pr)
    avail_h = max(4, (y2 - y1) - pt - pb)
    scale = 3
    sfont = load_font(font_path, int(size * scale))
    ascent, descent = sfont.getmetrics()
    line_h = int((ascent + descent) * line_spacing)
    total_h = line_h * len(lines)
    if total_h > avail_h * scale and len(lines) > 1:
        tight = max(0.85, line_spacing * (avail_h * scale) / total_h)
        line_h = int((ascent + descent) * tight)
        total_h = line_h * len(lines)
    top = pt * scale
    if valign == "top":
        y = top
    elif valign == "bottom":
        y = max(top, avail_h * scale - total_h)
    else:
        y = top + max(0, (avail_h * scale - total_h) // 2)

    sw, sh = (x2 - x1) * scale, (y2 - y1) * scale
    layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    max_line_w = 0
    for ln in lines:
        w = int(round(dr.textlength(ln, font=sfont)))
        max_line_w = max(max_line_w, w)
        if align == "left":
            tx = pl * scale
        elif align == "right":
            tx = max(pl * scale, avail_w * scale - w)
        else:
            tx = pl * scale + max(0, (avail_w * scale - w) // 2)
        dr.text((tx, y), ln, font=sfont, fill=(*color, 255), stroke_width=0)
        y += line_h
    lanczos = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
    layer = layer.resize((x2 - x1, y2 - y1), lanczos)
    return {
        "layer": layer,
        "max_line_w": max_line_w / scale,
        "total_h": total_h / scale,
        "avail_w": avail_w,
        "avail_h": avail_h,
    }


def fit_text(box: tuple[int, int, int, int], specs: list[str],
             font_rules: dict, edit: dict, font_path: str | None,
             color: tuple[int, int, int]) -> tuple[list[str], int, dict]:
    x1, y1, x2, y2 = box
    pad = edit.get("padding") or font_rules.get("padding") or [2, 1, 2, 1]
    if isinstance(pad, (int, float)):
        pad = [pad] * 4
    pad = tuple(int(v) for v in (pad + [2, 1, 2, 1])[:4])
    avail_w = max(4, (x2 - x1) - pad[0] - pad[2])
    avail_h = max(4, (y2 - y1) - pad[1] - pad[3])
    r_min = float(font_rules.get("min_font_size", 10))
    r_max = float(font_rules.get("max_font_size", 96))
    target = edit.get("font_size") or font_rules.get("font_size") or font_rules.get("default_font_size")
    if target is None:
        # Estimate from the height of the erased glyph mask
        mh = float(edit.get("_old_text_height") or 0)
        target = max(12, min(42, mh * 1.25)) if mh else max(14, min(30, avail_h * 0.8))
    target = max(r_min, min(r_max, float(target)))
    min_size = max(8.0, float(edit.get("min_font_size") or r_min), target * 0.55)
    spacing = float(edit.get("line_spacing") or font_rules.get("line_spacing") or 1.08)
    align = edit.get("align") or font_rules.get("align") or "center"
    valign = edit.get("valign") or "center"
    cjk = any(CJK_RE.search(s) for s in specs)

    size = int(round(target))
    best = None
    while size >= int(math.floor(min_size)):
        font = load_font(font_path, size)
        lines = layout_lines(specs, font, avail_w, cjk)
        bbox_h = size * spacing * len(lines)
        max_w = max((font.getlength(ln) for ln in lines), default=0)
        if max_w <= avail_w + 1 and bbox_h <= avail_h + 2:
            best = (lines, size, {"fit": True, "scale_vs_target": round(size / target, 3)})
            break
        size -= 1
    if best is None:
        size = int(math.floor(min_size))
        font = load_font(font_path, size)
        lines = layout_lines(specs, font, avail_w, cjk)
        # Last resort: shrink interline spacing slightly; never delete text
        best = (lines, size, {"fit": False, "warning": "text exceeds box at min_font_size; widen box or lower min_font_size"})
    return best[0], best[1], best[2]


def process_edit(image: Image.Image, edit: dict, font_rules: dict) -> tuple[Image.Image, dict]:
    w, h = image.size
    x1, y1, x2, y2 = norm_box(edit["box"], w, h)
    arr = np.asarray(image.convert("RGB").crop((x1, y1, x2, y2))).copy()
    stats = border_stats(arr)
    action = str(edit.get("action") or "replace").lower()
    mask_mode = edit.get("mask_mode") or font_rules.get("mask_mode") or "contrast"
    mask = build_text_mask(arr, stats, mode=mask_mode, threshold=edit.get("mask_threshold"))
    if mask.any():
        ys, xs = np.where(mask)
        old_h = int(ys.max() - ys.min() + 1)
        old_w = int(xs.max() - xs.min() + 1)
    else:
        old_h, old_w = 0, 0
    auto_color = estimate_text_color(arr, mask, stats)
    color = parse_color(edit.get("color") or font_rules.get("color"), auto_color)
    bg = erase_text(arr, stats, mask, strategy=edit.get("erase") or font_rules.get("erase") or "auto",
                    custom_bg=edit.get("bg") or font_rules.get("bg"))

    patched = Image.fromarray(bg, "RGB")
    report: dict[str, Any] = {
        "id": edit.get("id"),
        "action": action,
        "box": [x1, y1, x2, y2],
        "old_text": edit.get("old_text", ""),
        "old_text_height": old_h,
        "old_text_width": old_w,
        "erased_pixels": int(mask.sum()),
        "bg_median": [int(round(float(v))) for v in stats["median"]],
        "bg_std": round(stats["std"], 2),
        "color": list(color),
        "new_text": "",
        "lines": [],
        "font_size": None,
        "font_path": None,
        "fit": True,
    }

    if action == "delete":
        specs: list[str] = []
    elif action == "bilingual":
        zh = edit.get("new_text_zh") or edit.get("zh") or ""
        en = edit.get("new_text_en") or edit.get("en") or ""
        order = edit.get("bilingual_order") or font_rules.get("bilingual_order") or "zh_en"
        specs = ([zh, en] if order == "zh_en" else [en, zh]) if (zh and en) else [zh or en]
    else:
        specs = edit.get("lines") if edit.get("lines") else [edit.get("new_text") or edit.get("replacement") or ""]
        specs = [s for s in specs if s is not None]

    joined = "\n".join(specs)
    if joined:
        bold = bool(edit.get("bold", font_rules.get("bold", False)))
        font_path = pick_font(joined, bold=bold, font_rules=font_rules,
                              extra_dirs=edit.get("font_dirs"))
        edit_for_fit = dict(edit)
        edit_for_fit["_old_text_height"] = old_h
        lines, size, fitinfo = fit_text((x1, y1, x2, y2), specs, font_rules, edit_for_fit, font_path, color)
        rendered = render_text_lines(
            patched, (x1, y1, x2, y2), lines, font_path, size, color,
            align=edit.get("align") or font_rules.get("align") or "center",
            valign=edit.get("valign") or "center",
            pad=edit.get("padding") or font_rules.get("padding") or [2, 1, 2, 1],
            line_spacing=float(edit.get("line_spacing") or font_rules.get("line_spacing") or 1.08),
        )
        patched = Image.alpha_composite(patched.convert("RGBA"), rendered["layer"]).convert("RGB")
        report.update({
            "new_text": joined,
            "lines": lines,
            "font_size": size,
            "font_path": font_path,
            "fit": fitinfo.get("fit", True),
            "line_width": round(rendered["max_line_w"], 1),
            "line_height": round(rendered["total_h"], 1),
            "avail_width": rendered["avail_w"],
            "avail_height": rendered["avail_h"],
        })
        if fitinfo.get("warning"):
            report["warning"] = fitinfo["warning"]
    return patched, report


def main() -> int:
    ap = argparse.ArgumentParser(description="Pixel-preserving scientific figure label editor")
    ap.add_argument("--input", required=True, help="Original figure PNG")
    ap.add_argument("--plan", required=True, help="JSON edit plan")
    ap.add_argument("--font-rules", help="Optional font_rules.json")
    ap.add_argument("--out", required=True, help="Output PNG path")
    ap.add_argument("--report", help="Optional JSON report path")
    args = ap.parse_args()

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    font_rules = json.loads(Path(args.font_rules).read_text(encoding="utf-8")) if args.font_rules and os.path.isfile(args.font_rules) else {}
    if isinstance(font_rules, dict) and "font_rules" in font_rules:
        font_rules = font_rules["font_rules"]
    img = Image.open(args.input).convert("RGB")
    orig_size = img.size
    result = img.copy()
    edits = plan.get("edits") or []
    reports = []
    used_boxes: list[tuple[int, int, int, int]] = []
    for ed in edits:
        box = norm_box(ed["box"], *orig_size)
        # Warn on overlapping edit boxes (never silently corrupt)
        for prev in used_boxes:
            ix = min(box[2], prev[2]) - max(box[0], prev[0])
            iy = min(box[3], prev[3]) - max(box[1], prev[1])
            if ix > 0 and iy > 0:
                print(f"WARNING: overlapping edit boxes {prev} and {box}", file=sys.stderr)
        used_boxes.append(box)
        patch, rep = process_edit(result, ed, font_rules)
        result.paste(patch, (box[0], box[1]))
        reports.append(rep)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    result.save(args.out, format="PNG")
    a0 = np.asarray(img)
    a1 = np.asarray(result)
    changed = np.any(a0 != a1, axis=2)
    allowed = np.zeros(changed.shape, dtype=bool)
    for x1, y1, x2, y2 in used_boxes:
        allowed[y1:y2, x1:x2] = True
    outside = int((changed & ~allowed).sum())
    summary = {
        "input": args.input,
        "output": args.out,
        "size": list(orig_size),
        "edit_count": len(edits),
        "changed_pixels": int(changed.sum()),
        "changed_pixels_outside_boxes": outside,
        "unchanged_ratio": round(1.0 - changed.sum() / changed.size, 6),
        "all_fit": all(r.get("fit", True) for r in reports),
        "edits": reports,
    }
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if outside == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
