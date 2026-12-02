# -*- coding: utf-8 -*-
"""把真实 Tk Canvas 的图元重绘成 PNG，用于在没有「屏幕录制」权限的环境里
检查 macOS 版面（字体、间距、遮挡）。

注意：这不是屏幕截图，是按 cv.find_all() 里真实的类型/坐标/颜色/字体
逐图元重放的渲染图 —— 几何与文案真实，栅格化由 Pillow 完成，
所以边缘（圆角、抗锯齿）与原窗口会有细微差异。

用法：python3 tests/render_preview.py [输出路径]
"""
from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import pojia_ui  # noqa: E402

SS = 3  # 超采样倍数，抗锯齿用

# 新版 macOS 把 PingFang.ttc 收进了 AssetsV2（没有稳定路径），
# 预览图统一用系统自带的 Hiragino Sans GB（同样覆盖 GB 汉字，字形接近）。
CJK_TTC = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FONT_CANDIDATES = {
    "PingFang SC": [CJK_TTC],
    "Microsoft YaHei UI": [CJK_TTC],
    "Hiragino Sans GB": [CJK_TTC],
}


def load_font(family: str, px: int, bold: bool):
    for p in FONT_CANDIDATES.get(family, []) + [CJK_TTC, "/System/Library/Fonts/Helvetica.ttc"]:
        try:
            if Path(p).exists():
                # Hiragino Sans GB.ttc: 0=W3(常规) 1=W6(粗)
                idx = 1 if bold else 0
                return ImageFont.truetype(p, px, index=idx)
        except Exception:
            continue
    return ImageFont.load_default()


def smooth_polygon(pts, steps=16):
    """Catmull-Rom 近似 Tk 的 smooth=True 样条，够画圆角矩形。"""
    if len(pts) < 3:
        return pts
    out = []
    n = len(pts)
    ext = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def coords_pairs(cv, item):
    c = cv.coords(item)
    return [(c[i], c[i + 1]) for i in range(0, len(c) - 1, 2)]


def color(cv, item, opt, default=None):
    try:
        v = cv.itemcget(item, opt)
        if not v or v in ("", "none"):
            return default
        return v
    except Exception:
        return default


def render(out_path: Path, scale_root=None):
    root = tk.Tk()
    root.withdraw()
    root.tk.call("tk", "scaling", pojia_ui.TK_SCALING)
    app = pojia_ui.App(root)
    root.update_idletasks()
    root.update()

    cv = app.cv
    W, H = pojia_ui.W, app.h
    img = Image.new("RGBA", (W * SS, H * SS), (6, 8, 12, 255))
    d = ImageDraw.Draw(img, "RGBA")

    for it in cv.find_all():
        typ = cv.type(it)
        st = cv.itemcget(it, "state")
        if st == "hidden":
            continue
        fill = color(cv, it, "fill")
        outline = color(cv, it, "outline")
        try:
            width = float(cv.itemcget(it, "width") or 0)
        except Exception:
            width = 0.0

        if typ in ("rectangle", "oval", "polygon", "line"):
            pts = coords_pairs(cv, it)
            if typ == "polygon" and cv.itemcget(it, "smooth") not in ("0", "false", ""):
                pts = smooth_polygon(pts)
            if typ == "rectangle":
                (x0, y0), (x1, y1) = pts[0], pts[1]
                d.rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS],
                            fill=fill, outline=outline,
                            width=max(1, int(width * SS)) if outline else 0)
            elif typ == "oval":
                (x0, y0), (x1, y1) = pts[0], pts[1]
                d.ellipse([x0 * SS, y0 * SS, x1 * SS, y1 * SS],
                          fill=fill, outline=outline,
                          width=max(1, int(width * SS)) if outline else 0)
            elif typ == "line":
                flat = [(x * SS, y * SS) for x, y in pts]
                d.line(flat, fill=fill or "#000", width=max(1, int(width * SS)))
            elif typ == "polygon" and cv.itemcget(it, "smooth") in ("0", "false", ""):
                # 胶囊按真实半圆坐标绘制，避免套用卡片的小圆角。
                flat = [(x * SS, y * SS) for x, y in pts]
                d.polygon(flat, fill=fill)
                if outline:
                    d.line(flat + [flat[0]], fill=outline,
                           width=max(1, int(width * SS)), joint="curve")
            else:  # rr() 的圆角矩形
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                rad = min(12.0, 0.18 * min(x1 - x0, y1 - y0))
                d.rounded_rectangle(
                    [x0 * SS, y0 * SS, x1 * SS, y1 * SS],
                    radius=rad * SS, fill=fill, outline=outline,
                    width=max(1, int(width * SS)) if outline else 0)

        elif typ == "image":
            # 优先用 "logo:<name>" 标签回原图；Tk 的 image write 对 RGBA 会报 wrong mode
            tags = cv.gettags(it)
            name = next((t.split(":", 1)[1] for t in tags if t.startswith("logo:")), None)
            if name:
                src = SRC / "assets" / "logos" / f"{name}.png"
                bb = cv.bbox(it)
                if src.is_file() and bb:
                    try:
                        li = Image.open(src).convert("RGBA")
                        w, h = max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1])
                        li = li.resize((w * SS, h * SS), Image.LANCZOS)
                        img.alpha_composite(li, (bb[0] * SS, bb[1] * SS))
                    except Exception as ex:
                        print("  [preview] logo 跳过:", ex)

        elif typ == "text":
            txt = cv.itemcget(it, "text")
            if not txt:
                continue
            fspec = cv.itemcget(it, "font")
            f = tkfont.Font(font=fspec)
            a = f.actual()
            bold = "bold" in str(fspec) or a.get("weight") == "bold"
            # 字号换算不可靠（Tk 可能把 pt 归一到 px），改成「按真实渲染宽度反解 PIL 字号」：
            # 用 Tk 量出的文字宽度校准，保证预览图的字宽与真窗口一致。
            target_w = f.measure(txt)
            # 目标是「1x 像素」，但画布是 SS 倍大 → 字号也要按 SS 放大，
            # 否则缩回去之后文字会整体小 SS 倍（之前预览图偏小的原因）
            px = max(6, int(round(int(a.get("size", 10) or 10)
                                  * float(root.tk.call("tk", "scaling"))))) * SS
            pil_font = load_font(str(a.get("family", "PingFang SC")), px, bold)
            if target_w > 0:
                try:
                    w0 = d.textlength(txt, font=pil_font)
                    if w0 > 0:
                        px = max(6, int(round(px * target_w * SS / w0)) // SS * SS if False
                                 else max(6, int(round(px * (target_w * SS) / w0))))
                        pil_font = load_font(str(a.get("family", "PingFang SC")), px, bold)
                except Exception:
                    pass
            anchor = cv.itemcget(it, "anchor")
            x, y = coords_pairs(cv, it)[0]
            pil_anchor = {"center": "mm", "w": "lm", "e": "rm",
                          "n": "mt", "s": "mb", "nw": "lt", "ne": "rt"}.get(anchor, "lt")
            d.text((x * SS, y * SS), txt, font=pil_font, fill=fill or "#ffffff",
                   anchor=pil_anchor)

    img = img.convert("RGB").resize((W, H), Image.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    root.destroy()
    return out_path


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parent.parent / "dist" / "ui-preview.png"
    print("wrote", render(out))
