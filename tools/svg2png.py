#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""极简 SVG 路径 → PNG 光栅化器（只为品牌图标这类「单色 path」服务）。

为什么自己写：这台机器上 Chrome headless 被沙箱挡住、没有 librsvg/cairo，
而图标是 simple-icons 那种一个 <path d="..."> 的形状，规则简单到不需要通用渲染器。

支持：M/m L/l H/h V/v C/c S/s Q/q T/t A/a Z/z、多子路径、even-odd 填充。
不支持：渐变、滤镜、clipPath、文字（遇到就退回字母块）。

用法：
    python3 tools/svg2png.py in.svg out.png --size 56 --color "#ffffff"
    python3 tools/svg2png.py --batch tools/logo-src src/assets/logos --size 56
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SS = 4          # 超采样倍数


# ---------------------------------------------------------------- 路径解析
TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _flatten_cubic(p0, p1, p2, p3, out, steps=12):
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        out.append((x, y))


def _flatten_quad(p0, p1, p2, out, steps=10):
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        out.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                    mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))


def _arc_points(p0, rx, ry, phi_deg, large, sweep, p1, steps=24):
    """SVG 椭圆弧 → 采样点（按 spec 的端点参数化）。"""
    if rx == 0 or ry == 0 or p0 == p1:
        return [p1]
    phi = math.radians(phi_deg)
    cos_p, sin_p = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2
    rx, ry = abs(rx), abs(ry)
    lam = (x1p**2) / (rx**2) + (y1p**2) / (ry**2)
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = max(0.0, rx**2 * ry**2 - rx**2 * y1p**2 - ry**2 * x1p**2)
    den = rx**2 * y1p**2 + ry**2 * x1p**2
    coef = math.sqrt(num / den) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cos_p * cxp - sin_p * cyp + (p0[0] + p1[0]) / 2
    cy = sin_p * cxp + cos_p * cyp + (p0[1] + p1[1]) / 2

    def ang(ux, uy, vx, vy):
        d = (ux * vx + uy * vy) / (math.hypot(ux, uy) * math.hypot(vx, vy) + 1e-12)
        a = math.acos(max(-1.0, min(1.0, d)))
        return -a if ux * vy - uy * vx < 0 else a

    theta1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dtheta = ang((x1p - cxp) / rx, (y1p - cyp) / ry,
                 (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dtheta > 0:
        dtheta -= 2 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2 * math.pi
    pts = []
    for i in range(1, steps + 1):
        t = theta1 + dtheta * i / steps
        x = cx + rx * math.cos(t) * cos_p - ry * math.sin(t) * sin_p
        y = cy + rx * math.cos(t) * sin_p + ry * math.sin(t) * cos_p
        pts.append((x, y))
    return pts


def parse_path(d: str) -> list[list[tuple[float, float]]]:
    """把 path 的 d 拆成若干子路径的点列（已扁平化）。"""
    toks = TOKEN_RE.findall(d)
    i = 0
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    prev_ctrl = None
    cmd = None
    subs: list[list[tuple[float, float]]] = []
    pts: list[tuple[float, float]] = []

    def num():
        nonlocal i
        v = float(toks[i]); i += 1
        return v

    def flush():
        nonlocal pts
        if len(pts) > 2:
            subs.append(pts)
        pts = []

    while i < len(toks):
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]; i += 1
            if cmd in "Zz":
                if pts:
                    pts.append(start)
                flush()
                cur = start
                prev_ctrl = None
                continue
        rel = cmd.islower()
        c = cmd.upper()
        if c == "M":
            x, y = num(), num()
            if rel:
                x, y = cur[0] + x, cur[1] + y
            flush()
            cur = start = (x, y)
            pts = [cur]
            prev_ctrl = None
            cmd = "l" if rel else "L"          # 后续隐式 lineto
        elif c == "L":
            x, y = num(), num()
            if rel:
                x, y = cur[0] + x, cur[1] + y
            cur = (x, y); pts.append(cur); prev_ctrl = None
        elif c == "H":
            x = num()
            x = cur[0] + x if rel else x
            cur = (x, cur[1]); pts.append(cur); prev_ctrl = None
        elif c == "V":
            y = num()
            y = cur[1] + y if rel else y
            cur = (cur[0], y); pts.append(cur); prev_ctrl = None
        elif c == "C":
            p1 = (num(), num()); p2 = (num(), num()); p3 = (num(), num())
            if rel:
                p1 = (p1[0] + cur[0], p1[1] + cur[1])
                p2 = (p2[0] + cur[0], p2[1] + cur[1])
                p3 = (p3[0] + cur[0], p3[1] + cur[1])
            _flatten_cubic(cur, p1, p2, p3, pts)
            prev_ctrl = p2; cur = p3
        elif c == "S":
            p2 = (num(), num()); p3 = (num(), num())
            if rel:
                p2 = (p2[0] + cur[0], p2[1] + cur[1])
                p3 = (p3[0] + cur[0], p3[1] + cur[1])
            p1 = (2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1]) if prev_ctrl else cur
            _flatten_cubic(cur, p1, p2, p3, pts)
            prev_ctrl = p2; cur = p3
        elif c == "Q":
            p1 = (num(), num()); p2 = (num(), num())
            if rel:
                p1 = (p1[0] + cur[0], p1[1] + cur[1])
                p2 = (p2[0] + cur[0], p2[1] + cur[1])
            _flatten_quad(cur, p1, p2, pts)
            prev_ctrl = p1; cur = p2
        elif c == "T":
            p2 = (num(), num())
            if rel:
                p2 = (p2[0] + cur[0], p2[1] + cur[1])
            p1 = (2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1]) if prev_ctrl else cur
            _flatten_quad(cur, p1, p2, pts)
            prev_ctrl = p1; cur = p2
        elif c == "A":
            rx, ry, rot, large, sweep = num(), num(), num(), num(), num()
            x, y = num(), num()
            if rel:
                x, y = cur[0] + x, cur[1] + y
            pts.extend(_arc_points(cur, rx, ry, rot, bool(large), bool(sweep), (x, y)))
            cur = (x, y); prev_ctrl = None
        else:
            i += 1
    flush()
    return subs


def _parse_transform(t: str):
    """把 translate/scale/rotate/matrix 折成一个 2x3 仿射矩阵。"""
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)          # a b c d e f

    def mul(n, o):
        a, b, c, d, e, f = m
        na, nb, nc, nd, ne, nf = n
        return (a * na + c * nb, b * na + d * nb,
                a * nc + c * nd, b * nc + d * nd,
                a * ne + c * nf + e, b * ne + d * nf + f)

    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", t or ""):
        v = [float(x) for x in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", args)]
        if name == "translate" and v:
            m = mul((1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0), m)
        elif name == "scale" and v:
            sy = v[1] if len(v) > 1 else v[0]
            m = mul((v[0], 0, 0, sy, 0, 0), m)
        elif name == "rotate" and v:
            import math as _m
            a = _m.radians(v[0]); ca, sa = _m.cos(a), _m.sin(a)
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                m = mul((1, 0, 0, 1, cx, cy), m)
                m = mul((ca, sa, -sa, ca, 0, 0), m)
                m = mul((1, 0, 0, 1, -cx, -cy), m)
            else:
                m = mul((ca, sa, -sa, ca, 0, 0), m)
        elif name == "matrix" and len(v) == 6:
            m = mul(tuple(v), m)
    return m


def _paths(svg_text: str):
    """抽出所有 <path>：d + fill + transform。"""
    out = []
    for tag in re.findall(r"<path\b[^>]*>", svg_text):
        d = re.search(r'\sd="([^"]+)"', tag)
        if not d:
            continue
        fill = re.search(r'fill="([^"]+)"', tag)
        tr = re.search(r'transform="([^"]+)"', tag)
        op = re.search(r'fill-opacity="([^"]+)"', tag)
        out.append({
            "d": d.group(1),
            "fill": fill.group(1) if fill else None,
            "transform": _parse_transform(tr.group(1)) if tr else None,
            "opacity": float(op.group(1)) if op else 1.0,
        })
    return out


def render(svg_text: str, size: int, color: str = "#ffffff",
           viewbox: tuple | None = None) -> Image.Image:
    paths = _paths(svg_text)
    if not paths:
        raise ValueError("没有 <path d=...>，这个图标不支持（可能用了渐变/滤镜）")
    vb = viewbox
    if not vb:
        m = re.search(r'viewBox="([^"]+)"', svg_text)
        vb = tuple(float(x) for x in m.group(1).replace(",", " ").split()) if m else (0, 0, 24, 24)
    vx, vy, vw, vh = vb

    S = size * SS

    # 先算出所有 path 经过 transform 后的实际包围盒，再按包围盒自适应缩放。
    # 有些图标库的 viewBox 与 path 坐标系不一致（靠 transform 缩放），
    # 硬套 viewBox 会把图形放大一圈、糊满画布；自适应更稳。
    allpts = []
    parsed = []
    for p in paths:
        subs = parse_path(p["d"])
        m = p["transform"]
        tp = []
        for sp in subs:
            for x, y in sp:
                if m:
                    a, b, c, d_, e, f = m
                    x, y = a * x + c * y + e, b * x + d_ * y + f
                tp.append((x, y))
        parsed.append((p, subs, m))
        allpts.extend(tp)

    if not allpts:
        raise ValueError("路径解析为空")
    minx = min(x for x, _ in allpts); maxx = max(x for x, _ in allpts)
    miny = min(y for _, y in allpts); maxy = max(y for _, y in allpts)
    cw, chh = max(1e-6, maxx - minx), max(1e-6, maxy - miny)
    scale = min(S / cw, S / chh)
    ox = (S - cw * scale) / 2 - minx * scale
    oy = (S - chh * scale) / 2 - miny * scale

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    for p in paths:
        subs = parse_path(p["d"])
        if not subs:
            continue
        m = p["transform"]
        mask = Image.new("L", (S, S), 0)
        for sp in subs:
            pts = []
            for x, y in sp:
                if m:
                    a, b, c, d_, e, f = m
                    x, y = a * x + c * y + e, b * x + d_ * y + f
                pts.append((x * scale + ox, y * scale + oy))
            layer = Image.new("L", (S, S), 0)
            ImageDraw.Draw(layer).polygon(pts, fill=255)
            mask = Image.fromarray(_xor(mask, layer))     # even-odd 挖孔
        fill = p["fill"]
        if not fill or fill in ("none", "currentColor") or fill.startswith("url("):
            col = _rgba(color)
        else:
            col = _rgba(fill)
        if p["opacity"] < 1:
            col = col[:3] + (int(255 * p["opacity"]),)
        canvas.paste(Image.new("RGBA", (S, S), col), (0, 0), mask)

    return canvas.resize((size, size), Image.LANCZOS)


def _xor(a: Image.Image, b: Image.Image):
    try:
        import numpy as np
        aa = np.asarray(a) > 127
        bb = np.asarray(b) > 127
        return ((aa ^ bb) * 255).astype("uint8")
    except Exception:
        from PIL import ImageChops
        return ImageChops.logical_xor(a.convert("1"), b.convert("1")).convert("L")


def _rgba(color: str) -> tuple:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def main() -> int:
    args = sys.argv[1:]
    if "--batch" in args:
        i = args.index("--batch")
        src, dst = Path(args[i + 1]), Path(args[i + 2])
        size = int(args[args.index("--size") + 1]) if "--size" in args else 56
        color = args[args.index("--color") + 1] if "--color" in args else "#ffffff"
        dst.mkdir(parents=True, exist_ok=True)
        ok = bad = 0
        for svg in sorted(src.glob("*.svg")):
            try:
                img = render(svg.read_text(encoding="utf-8"), size, color)
                img.save(dst / (svg.stem + ".png"))
                print(f"  ✓ {svg.stem}.png  {img.size}")
                ok += 1
            except Exception as e:
                print(f"  ✗ {svg.stem}: {e}")
                bad += 1
        print(f"完成：{ok} 个，跳过 {bad} 个")
        return 0 if ok else 1

    if len(args) < 2:
        print(__doc__)
        return 2
    src, out = Path(args[0]), Path(args[1])
    size = int(args[args.index("--size") + 1]) if "--size" in args else 56
    color = args[args.index("--color") + 1] if "--color" in args else "#ffffff"
    render(src.read_text(encoding="utf-8"), size, color).save(out)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
