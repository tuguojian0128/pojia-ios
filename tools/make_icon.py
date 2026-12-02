#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 App 图标（.icns）。

原 exe 没有可用图标（Windows 版用默认图标），mac 版重新画一个：
深色圆角底 + 品牌橙「破」字 + 右下角绿色状态点，和界面配色一致。

用法：python3 tools/make_icon.py [输出目录]
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG = (18, 22, 32)
BG2 = (10, 13, 20)
ORANGE = (255, 176, 32)
GREEN = (34, 197, 94)
CJK_TTC = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def draw_icon(size: int) -> Image.Image:
    S = size * 4                      # 4x 超采样
    pad = int(S * 0.06)
    r = int(S * 0.235)                # 接近 macOS Big Sur 圆角比例

    # 渐变底（先铺满全图，再用圆角蒙版裁出来，避免在圆角外漏色）
    grad = Image.new("RGB", (S, S), BG)
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / max(1, S - 1)
        col = tuple(int(BG[c] + (BG2[c] - BG[c]) * t) for c in range(3))
        gd.line([(0, y), (S, y)], fill=col)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, S - pad, S - pad], radius=r, fill=255)

    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    im.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(im)

    # 橙色描边，呼应界面里的「深度补丁」配色
    d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=r,
                        outline=ORANGE + (160,), width=max(2, S // 160))

    glyph = "破"
    fs = int(S * 0.46)
    font = ImageFont.truetype(CJK_TTC, fs, index=1)   # W6
    try:
        bbox = d.textbbox((0, 0), glyph, font=font)
    except Exception:
        bbox = (0, 0, fs, fs)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((S - w) / 2 - bbox[0], (S - h) / 2 - bbox[1] - S * 0.02),
           glyph, font=font, fill=ORANGE + (255,))

    # 右下角状态点
    dot = int(S * 0.09)
    cx, cy = S * 0.735, S * 0.735
    d.ellipse([cx - dot, cy - dot, cx + dot, cy + dot], fill=GREEN + (255,))

    return im.resize((size, size), Image.LANCZOS)


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    icns = out_dir / "icon.icns"

    with tempfile.TemporaryDirectory() as td:
        iconset = Path(td) / "icon.iconset"
        iconset.mkdir()
        for base in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = base * scale
                name = f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png"
                draw_icon(px).save(iconset / name)
        draw_icon(1024).save(out_dir / "icon-1024.png")
        r = subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("iconutil 失败：", r.stderr)
            return 1
    print("wrote", icns, icns.stat().st_size, "bytes")
    print("wrote", out_dir / "icon-1024.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
