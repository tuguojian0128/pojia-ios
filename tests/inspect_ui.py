# -*- coding: utf-8 -*-
"""macOS 版面体检：在真 Tk（Aqua）里建窗，量每段文字的包围盒，
找出「换了 PingFang SC 之后溢出卡片 / 超出窗口」的排版问题。

Windows 版的坐标是按 Microsoft YaHei UI 手调的；mac 字体度量不同，
所以这里不是像素比对，而是几何约束校验：
  · 字体真的解析到了 PingFang SC（没回落成默认西文字体 → 中文会豆腐块）
  · 席位名 / 路径 / 页脚文字不越界
  · 卡片、开关不重叠

用法：python3 tests/inspect_ui.py   （会短暂弹窗后自动关闭）
"""
from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import pojia_ui  # noqa: E402


def bbox(cv, item):
    try:
        return cv.bbox(item)
    except Exception:
        return None


def main() -> int:
    root = tk.Tk()
    root.withdraw()
    root.tk.call("tk", "scaling", pojia_ui.TK_SCALING)
    app = pojia_ui.App(root)
    root.update_idletasks()
    root.update()

    cv = app.cv
    W = pojia_ui.W
    problems = []

    import tkinter.font as tkfont
    actual = None
    for it in cv.find_all():
        if cv.type(it) == "text":
            f = tkfont.Font(font=cv.itemcget(it, "font"))
            actual = f.actual()
            break
    print("scaling      :", root.tk.call("tk", "scaling"))
    print("window       :", root.geometry(), f"(h={app.h})")
    print("font family  :", actual.get("family") if actual else "?")

    fam = str(actual.get("family", "")) if actual else ""
    if "PingFang" not in fam and "Heiti" not in fam and "Hiragino" not in fam:
        problems.append(f"字体未解析到中文字体：{fam}")

    # 逐卡片：名称/路径文本必须留在卡片内（卡片右边界 x2 = W-14，开关区从 x2-58 开始）
    card_right = W - 14
    for key, ci in app.card_items.items():
        for item, label, limit in ((ci["name"], "name", card_right - 62),
                                   (ci["sub"], "sub", card_right - 62)):
            bb = bbox(cv, item)
            if not bb:
                continue
            x0, y0, x1, y1 = bb
            if x1 > limit:
                problems.append(f"{key}/{label} 文本右缘 {x1} 超过 {limit}")
            print(f"  {key:14s} {label:4s} bbox=({x0},{y0},{x1},{y1}) 宽={x1 - x0}")

    # 状态行 / 页脚不得出界
    for item in (getattr(app, "status_id", None),):
        bb = bbox(cv, item)
        if bb and (bb[0] < 0 or bb[2] > W):
            problems.append(f"顶部文字出界：{bb}")

    items = cv.find_all()
    print("canvas items :", len(items))

    # 所有图元必须落在窗口内（小屏压缩行高时最容易踩到）
    max_bottom = 0
    for it in items:
        bb = bbox(cv, it)
        if not bb:
            continue
        if cv.type(it) == "line" and cv.itemcget(it, "width") in ("1", "2", "2.0"):
            # 背景渐变线故意画满整幅（宽 2 会向外多出几像素），不参与出界判断
            continue
        max_bottom = max(max_bottom, bb[3])
        if bb[3] > app.h + 1 or bb[0] < -1 or bb[2] > W + 1:
            problems.append(f"图元越界：{cv.type(it)} bbox={bb} (窗口 {W}x{app.h})")
    print("最下沿      :", max_bottom, "/", app.h)
    if cv.winfo_reqheight() != app.h and app.h == pojia_ui.H:
        pass

    # 席位卡片互不重叠
    ys = []
    for ci in app.card_items.values():
        bb = bbox(cv, ci["bg"])
        if bb:
            ys.append((bb[1], bb[3]))
    ys.sort()
    for (a0, a1), (b0, b1) in zip(ys, ys[1:]):
        if b0 < a1:
            problems.append(f"卡片重叠：{a1} > {b0}")

    # 导出 PostScript（能转就留一张矢量图，转不了不影响结论）
    ps_out = Path(__file__).resolve().parent.parent / "dist" / "ui-preview.ps"
    try:
        ps_out.parent.mkdir(parents=True, exist_ok=True)
        cv.postscript(file=str(ps_out), colormode="color", width=W, height=app.h)
        print("postscript   :", ps_out)
    except Exception as ex:
        print("postscript   : 不可用（", ex, "）")

    root.destroy()

    print()
    if problems:
        print("版面问题：")
        for p in problems:
            print("  -", p)
        return 1
    print("版面体检通过：无越界 / 无重叠")
    return 0


if __name__ == "__main__":
    sys.exit(main())
