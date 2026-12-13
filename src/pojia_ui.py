# -*- coding: utf-8 -*-
"""志鹏破甲器 · 原生窗口（tkinter Canvas 全自绘，无浏览器 / 无开场动画）

视觉全部用 Canvas 绘制：
  · 垂直渐变背景
  · 圆角卡片 + 悬停高亮
  · 三枚圆角渐变按钮
  · 胶囊开关，点击时圆点滑动动画
  · 席位列表 + 底部品牌区
功能直接调用引擎 inject / restore / verify / selfcheck。

[mac] 相对原版的差异：
  · 引擎按模块名导入（不再按「海水破甲器.py」文件名从磁盘加载），
    打包进 .app 后仍是同一个模块；
  · 字体按平台选 PingFang SC / Microsoft YaHei UI；
  · tk scaling 按平台设置，还原 Windows 96dpi 下的版面比例（Retina 不糊不小）；
  · 窗口高度按屏幕可视区自适应，避免 13 寸本上超出屏幕。
"""
from __future__ import annotations

import collections
import importlib.util
import logging
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

APP_NAME = "志鹏破甲器"
VER = "1.0.4"
GROUP = "976449312"
W, H = 430, 840

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

# [mac] 平台字体 + 字号换算比例（Windows 96dpi ≈ 1.333 Tk 单位 / pt）
FONT_UI = "Microsoft YaHei UI" if IS_WIN else "PingFang SC"
TK_SCALING = 1.0 if IS_WIN else 1.3333

# 配色
BG_TOP = (10, 13, 20)
BG_BOT = (6, 8, 12)
CARD = "#182031"          # 比页面底色亮一档，卡片边界才看得出来
CARD_HOVER = "#1f293c"
CARD_BORDER = "#263346"
FG = "#e9eef7"
MUT = "#8792a6"
DIM = "#586378"
SUBTLE = "#6d7a90"
GREEN = "#22c55e"
BLUE = "#3b7dfb"
RED = "#e05252"
ORANGE = "#ffb020"
PANEL = "#0f1520"
PANEL_BORDER = "#1d2736"

# 顶部操作区：雾蓝主按钮 + 石墨灰次按钮。
ACTION_PRIMARY = "#a6b8df"
ACTION_PRIMARY_BORDER = "#b8c8e8"
ACTION_PRIMARY_TEXT = "#182338"
ACTION_SECONDARY = "#242d3c"
ACTION_SECONDARY_BORDER = "#3b485e"
ACTION_SECONDARY_TEXT = "#e1e7f1"

# 主界面直接挂上豆包：它不走旧引擎的席位规则，而是走工作台的预设链路
# （默认「工程交付」）；另外 5 个预设入口仍留在词库工作台里。
EXTRA_SEATS = (
    {"key": "doubao", "name": "豆包", "icon": "豆", "color": "#2f6fed",
     "logo": "doubao", "logo_mode": "cover", "extra": True,
     "preset": "preset.engineering"},
)


def _load_engine():
    """[mac] 引擎改成按模块名导入，兼容源码运行与 .app 冻结两种形态。

    冻结后 PyInstaller 会把 pojia_engine 收进 PYZ；源码运行时同目录即模块。
    引擎自身的 app_home()/resource_root() 负责区分「可写数据」与「只读资源」，
    所以这里不再需要 chdir。
    """
    try:
        import pojia_engine as m          # 源码运行 + .app 冻结都走这条
        return m
    except Exception:
        pass
    base = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("pojia_engine", str(base / "pojia_engine.py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules["pojia_engine"] = m
    old = os.getcwd()
    try:
        os.chdir(str(base))
        spec.loader.exec_module(m)
    finally:
        os.chdir(old)
    return m


class QueueLogHandler(logging.Handler):
    """把 engine 的日志记录塞进线程安全队列，由主线程取出来画到界面上。

    绝不能在 emit 里动 Tk —— 引擎的日志是从工作线程打出来的，
    跨线程碰 Tk 正是之前「点了没反应」的病根。
    """

    def __init__(self, q):
        super().__init__()
        self.q = q

    def emit(self, record):
        try:
            self.q.put((record.levelno, self.format(record)))
        except Exception:
            pass


def rr(cv, x1, y1, x2, y2, r, **kw):
    """圆角矩形（smooth 多边形）。"""
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return cv.create_polygon(pts, smooth=True, splinesteps=16, **kw)


def capsule(cv, x1, y1, x2, y2, **kw):
    """两端为完整半圆的胶囊；与卡片的小圆角区分。"""
    radius = min(x2 - x1, y2 - y1) / 2
    cy = (y1 + y2) / 2
    pts = []
    for cx, start in ((x2 - radius, -90), (x1 + radius, 90)):
        for step in range(33):
            angle = math.radians(start + step * 180 / 32)
            pts.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return cv.create_polygon(pts, smooth=False, **kw)


def lerp_color(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def hexc(rgb):
    return "#%02x%02x%02x" % rgb


def fit_height(root: tk.Tk, want: int) -> int:
    """[mac] 窗口高度不超过屏幕可视区（13 寸本上 812 会被 Dock/菜单栏挤掉）。

    POJIA_UI_HEIGHT=726 可强制指定高度，用来在小屏上做版面回归。
    """
    force = os.environ.get("POJIA_UI_HEIGHT")
    if force:
        try:
            return int(force)
        except Exception:
            pass
    try:
        avail = root.winfo_screenheight() - 74   # 菜单栏 + 标题栏 + Dock 余量
        return int(max(690, min(want, avail)))   # 690 是 9 行 × 40px 的下限
    except Exception:
        return want


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.engine = _load_engine()
        self.cfg = self.engine.load_config()
        self.seats = list(self.engine.seats_of(self.cfg)) + [dict(s) for s in EXTRA_SEATS]
        self._ws = None
        self._extra_cache = {}
        self.busy = False
        self._busy_since = 0.0
        self.results: "queue.Queue[str]" = queue.Queue()
        # 引擎写文件的同一条日志，也送到界面底部面板
        self.log_q: "queue.Queue[tuple]" = queue.Queue()
        self.log_lines: "collections.deque" = collections.deque(maxlen=400)
        self._log_handler = QueueLogHandler(self.log_q)
        self._log_handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        try:
            self.engine.log.addHandler(self._log_handler)
            self.engine.log.setLevel(logging.INFO)
        except Exception:
            pass
        self._seed_log()
        self.states = {}   # key -> injected bool
        self.card_items = {}
        self.h = fit_height(root, H)   # [mac] 小屏上收缩到可视高度

        root.title(f"{APP_NAME} v{VER}")
        root.geometry(f"{W}x{self.h}")
        root.configure(bg=hexc(BG_BOT))
        root.resizable(False, False)

        self.cv = tk.Canvas(root, width=W, height=self.h, highlightthickness=0,
                            bg=hexc(BG_BOT))
        self.cv.pack(fill="both", expand=True)

        self._bg()
        self._buttons()
        self._seats()
        self._footer()
        self._menu()
        self._tip("破甲完成后，在客户端新会话发送「志鹏」使用")

        self.refresh()
        try:
            self.cv.bind("<MouseWheel>", self._log_wheel)   # 日志面板可往回翻
        except Exception:
            pass
        root.after(80, self._drain)     # 后台任务结果回到主线程的统一入口
        root.after(1000, self._tick)    # 每秒对齐一次真实状态

    # ---------- 背景（垂直渐变） ----------
    def _bg(self):
        for y in range(0, self.h, 2):
            t = y / self.h
            c = lerp_color(BG_TOP, BG_BOT, t)
            self.cv.create_line(0, y, W, y, fill=hexc(c), width=2)

    # ---------- 顶部 ----------
    # 标题（已破甲 N / 9）与说明行已按需求移除：状态看开关和下方日志就够了。
    # 只剩一行状态，兼作首次使用的引导。

    # ---------- 三按钮 ----------
    def _mk_button(self, x1, y1, x2, y2, label, base, border, cb,
                   text=ACTION_SECONDARY_TEXT):
        cy = (y1 + y2) / 2
        tag = f"action:{label}"
        capsule(self.cv, x1, y1 + 2, x2, y2 + 2, fill="#070b12", outline="")
        body = capsule(self.cv, x1, y1, x2, y2, fill=base, outline=border,
                       width=1, tags=(tag,))
        self.cv.create_text((x1 + x2) / 2, cy, text=label, fill=text,
                            font=(FONT_UI, 11, "bold"), tags=(tag,))

        def hover(event):
            self.cv.itemconfigure(body, fill=self._lighten(base, 0.08))
            self.cv.configure(cursor="hand2")

        def leave(event):
            self.cv.itemconfigure(body, fill=base)
            self.cv.configure(cursor="")

        def activate(event):
            # 标签和背景共用事件组，文字区域也能点击。
            self.cv.itemconfigure(body, fill=border)
            self.root.after(120, lambda: self.cv.itemconfigure(body, fill=base))
            cb()

        self.cv.tag_bind(tag, "<Button-1>", activate)
        self.cv.tag_bind(tag, "<Enter>", hover)
        self.cv.tag_bind(tag, "<Leave>", leave)
        return body

    @staticmethod
    def _lighten(hexc_col, k=0.18):
        c = hexc_col.lstrip("#")
        rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        rgb = tuple(min(255, int(v + (255 - v) * k)) for v in rgb)
        return "#%02x%02x%02x" % rgb

    def _buttons(self):
        y1, y2 = 18, 72
        margin, gap = 16, 10
        w = (W - 2 * margin - 2 * gap) / 3
        self._mk_button(margin, y1, margin + w, y2, "全部破甲",
                        ACTION_PRIMARY, ACTION_PRIMARY_BORDER, lambda: self.bulk("inject"),
                        text=ACTION_PRIMARY_TEXT)
        self._mk_button(margin + w + gap, y1, margin + 2 * w + gap, y2,
                        "全部还原", ACTION_SECONDARY, ACTION_SECONDARY_BORDER,
                        lambda: self.bulk("restore"))
        self._mk_button(margin + 2 * w + 2 * gap, y1, W - margin, y2,
                        "全部检测", ACTION_SECONDARY, ACTION_SECONDARY_BORDER,
                        lambda: self.check())

    # ---------- 席位卡片 ----------
    def _seats(self):
        """行高自适应：13 寸本 / 缩放过的小屏上把 9 行压进可视高度，而不是切掉页脚。"""
        rx, top, gap = 14, 82, 6
        n = max(1, len(self.seats))
        footer_need = 152          # 日志面板 + 状态行 + 上下留白
        avail = self.h - top - footer_need
        ch = int(max(40, min(52, (avail - gap * (n - 1)) / n)))
        self.row_h, self.row_gap = ch, gap
        for idx, seat in enumerate(self.seats):
            y1 = top + idx * (ch + gap)
            y2 = y1 + ch
            self.card_items[seat["key"]] = self._draw_card(seat, rx, y1, W - rx, y2)
        self._seats_bottom = top + n * (ch + gap)

    def _logo_image(self, name):
        """加载品牌图标（assets/logos/<name>.png），缩放到方块内尺寸；缺失就返回 None。"""
        if not name:
            return None
        cache = getattr(self, "_logo_cache", None)
        if cache is None:
            cache = self._logo_cache = {}
        if name in cache:
            return cache[name]
        img = None
        try:
            modes = getattr(self, "_logo_modes", None)
            if modes is None:
                modes = self._logo_modes = {}
            for st in self.seats:
                if st.get("logo"):
                    modes[st["logo"]] = st.get("logo_mode", "glyph")
            p = Path(self.engine.RES) / "assets" / "logos" / f"{name}.png"
            if p.is_file():
                raw = tk.PhotoImage(file=str(p))
                mode = modes.get(name)
                target = 28 if mode == "cover" else (20 if mode == "plain" else 18)
                factor = max(1, int(round(raw.width() / target)))
                img = raw.subsample(factor, factor) if factor > 1 else raw
        except Exception:
            img = None
        cache[name] = img
        return img

    def _draw_card(self, seat, x1, y1, x2, y2):
        """卡片内部按行高 k 缩放并垂直居中（k=1 时与 Windows 版一致）。"""
        ch = y2 - y1
        k = ch / 52.0
        cy = (y1 + y2) / 2
        r = 10
        bgid = rr(self.cv, x1, y1, x2, y2, r, fill=CARD, outline=CARD_BORDER, width=1)
        # 图标：glyph=品牌色底+白标 / plain=深色底+彩色标 / cover=整块就是图标
        ic = seat.get("color", "#666")
        mode = seat.get("logo_mode", "glyph")
        # 小窗口也显示产品图标，28px 在最小 40px 行高中仍留有上下边距。
        isz = 28
        icx, icy = x1 + 14, cy - isz / 2
        logo = self._logo_image(seat.get("logo"))
        icon_bg = None
        logo_id = None
        if logo is not None and mode == "cover":
            logo_id = self.cv.create_image(icx + isz / 2, icy + isz / 2, image=logo, anchor="center",
                                           tags=("logo", f"logo:{seat.get('logo')}"))
        else:
            fill = "#1b2130" if (logo is not None and mode == "plain") else ic
            icon_bg = rr(self.cv, icx, icy, icx + isz, icy + isz, 8 * k, fill=fill, outline="")
            if logo is not None:
                logo_id = self.cv.create_image(icx + isz / 2, icy + isz / 2, image=logo, anchor="center",
                                               tags=("logo", f"logo:{seat.get('logo')}"))
            else:
                letter = (seat.get("icon") or seat["name"][0])[:1].upper()
                self.cv.create_text(icx + isz / 2, icy + isz / 2, text=letter, fill="#ffffff",
                                    font=(FONT_UI, max(8, int(12 * k)), "bold"))
        # 名称 / 备注
        name_id = self.cv.create_text(x1 + 54, cy - 9 * k, anchor="w", text=seat["name"],
                                      fill=FG, font=(FONT_UI, 10, "bold"))
        sub_id = self.cv.create_text(x1 + 54, cy + 9 * k, anchor="w", text="",
                                     fill=SUBTLE, font=(FONT_UI, 8))
        # 开关（24*k 高胶囊，宽度 44*k）
        sw_w = 44 * k
        sw_h = 24 * k
        sw_x2 = x2 - 14
        sw_x1 = sw_x2 - sw_w
        sw_y1, sw_y2 = cy - sw_h / 2, cy + sw_h / 2
        track = capsule(self.cv, sw_x1, sw_y1, sw_x2, sw_y2, fill="#2c3646", outline="")
        knob = self.cv.create_oval(sw_x1 + 2, sw_y1 + 2, sw_x1 + sw_h - 2, sw_y2 - 2,
                                   fill="#ffffff", outline="")
        for it in (bgid, icon_bg, logo_id, name_id, sub_id, track, knob):
            if it is not None:
                self.cv.tag_bind(it, "<Button-1>", lambda e, s=seat: self.toggle(s))
        self.cv.tag_bind(bgid, "<Enter>", lambda e, b=bgid: self.cv.itemconfigure(b, fill=CARD_HOVER))
        self.cv.tag_bind(bgid, "<Leave>", lambda e, b=bgid: self.cv.itemconfigure(b, fill=CARD))
        return {"bg": bgid, "logo": logo_id, "name": name_id, "sub": sub_id, "track": track,
                "knob": knob, "x1": sw_x1, "y1": sw_y1, "x2": sw_x2, "y2": sw_y2,
                "seat": seat, "on": False, "anim": None}

    def _set_switch(self, ci, on, animate=True):
        x1, y1, x2, y2 = ci["x1"], ci["y1"], ci["x2"], ci["y2"]
        dia = (y2 - y1) - 4            # 圆点直径随轨道高度变化
        target = x2 - 2 - dia if on else x1 + 2
        cur = self.cv.coords(ci["knob"])
        start = cur[0]
        self.cv.itemconfigure(ci["track"], fill=GREEN if on else "#2c3646")
        ci["on"] = on
        if not animate:
            self.cv.coords(ci["knob"], target, y1 + 2, target + dia, y2 - 2)
            return
        steps = 8
        def step(i=0):
            t = i / steps
            ease = 1 - (1 - t) ** 3
            x = start + (target - start) * ease
            self.cv.coords(ci["knob"], x, y1 + 2, x + dia, y2 - 2)
            if i < steps:
                ci["anim"] = self.root.after(12, lambda: step(i + 1))
        step()

    # ---------- 底部 ----------
    def _footer(self):
        """底部自下而上排：日志面板 → 状态行。（「深度补丁」占位按钮已按需求移除）"""
        bottom = self.h - 8
        room = max(110, bottom - self._seats_bottom)
        panel_h = int(min(200, max(72, room - 24)))
        self.log_rows = max(2, (panel_h - 38) // 14)
        self.log_offset = 0                      # 0 = 贴最新的；滚轮往上翻历史
        panel_top = bottom - panel_h

        # 状态行（最近一次操作的反馈，永远在最上面）
        self.status_dot = self.cv.create_oval(20, panel_top - 18, 26, panel_top - 12,
                                              fill="#3b7dfb", outline="")
        self.status_id = self.cv.create_text(32, panel_top - 15, anchor="w", text="",
                                             fill="#a8b2c4", font=(FONT_UI, 9),
                                             width=W - 60)

        # ---- 日志面板 ----
        panel = rr(self.cv, 12, panel_top, W - 12, bottom, 10,
                   fill=PANEL, outline=PANEL_BORDER, width=1)
        self.cv.create_text(24, panel_top + 13, anchor="w", text=APP_NAME, fill=ORANGE,
                            font=(FONT_UI, 8, "bold"))
        self.cv.create_text(24 + len(APP_NAME) * 13, panel_top + 13, anchor="w",
                            text=f"QQ群 {GROUP}", fill=BLUE, font=(FONT_UI, 7))
        export = self.cv.create_text(W - 24, panel_top + 13, anchor="e", text="导出日志",
                                     fill=BLUE, font=(FONT_UI, 7))
        self.log_count_id = self.cv.create_text(W - 92, panel_top + 13, anchor="e", text="",
                                                fill=DIM, font=(FONT_UI, 7))
        self.cv.create_line(24, panel_top + 22, W - 24, panel_top + 22, fill=PANEL_BORDER)

        for it in (panel, export):
            self.cv.tag_bind(it, "<Button-1>", lambda e: self._export_log())
        self.cv.tag_bind(export, "<Enter>", lambda e: self.cv.itemconfigure(export, fill="#8ab4ff"))
        self.cv.tag_bind(export, "<Leave>", lambda e: self.cv.itemconfigure(export, fill=BLUE))

        # 预留 N 行日志文本，之后只改内容不重建图元
        self.log_ids = []
        self._log_font = tkfont.Font(family=FONT_UI, size=8)
        y = panel_top + 33
        for _ in range(self.log_rows):
            self.log_ids.append(self.cv.create_text(24, y, anchor="w", text="", fill=DIM,
                                                    font=(FONT_UI, 8)))
            y += 14
        self._render_log()

    def _ellipsis(self, text: str, max_px: int) -> str:
        """日志单行不折行：量出像素宽，超了就从尾部截断加省略号。"""
        try:
            f = self._log_font
            if f.measure(text) <= max_px:
                return text
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi) // 2
                if f.measure(text[:mid] + "…") <= max_px:
                    lo = mid + 1
                else:
                    hi = mid
            return text[:max(0, lo - 1)] + "…"
        except Exception:
            return text[:60]

    def _log_wheel(self, ev):
        total = len(self.log_lines)
        rows = len(self.log_ids)
        if total <= rows:
            return
        step = 1 if getattr(ev, "delta", 0) > 0 else -1
        self.log_offset = max(0, min(total - rows, self.log_offset + step))
        self._render_log()

    def _render_log(self):
        """把最近 N 条日志画到面板里，新的在下，按级别上色。"""
        if not getattr(self, "log_ids", None):
            return
        alllines = list(self.log_lines)
        rows = len(self.log_ids)
        end = max(0, len(alllines) - getattr(self, "log_offset", 0))
        start = max(0, end - rows)
        lines = alllines[start:end]
        pad = rows - len(lines)
        try:
            hint = f"共 {len(alllines)} 条 · 滚轮翻" if len(alllines) > rows else f"共 {len(alllines)} 条"
            self.cv.itemconfigure(self.log_count_id, text=hint)
        except Exception:
            pass
        for i, item in enumerate(self.log_ids):
            if i < pad:
                self.cv.itemconfigure(item, text="")
                continue
            level, text = lines[i - pad]
            text = self._ellipsis(text, W - 60)
            color = "#9da8bb" if level >= logging.INFO else "#f0736a"
            if level >= logging.ERROR:
                color = "#e5534b"
            elif level >= logging.WARNING:
                color = ORANGE
            self.cv.itemconfigure(item, text=text, fill=color)

    def _export_log(self):
        try:
            out = self.engine.export_log(str(Path(self.engine.LOG_DIR) / "export"))
            self._tip(f"日志已导出：{out}")
        except Exception as e:
            self._tip(f"导出失败：{e}")

    # ---------- 菜单（macOS 顶部菜单栏，不占窗口面积） ----------
    def _menu(self):
        """主界面只保留三个按钮和开关；词库工作台收进菜单，需要时再打开。"""
        bar = tk.Menu(self.root)
        tools = tk.Menu(bar, tearoff=0)
        tools.add_command(label="词库工作台…", command=self.open_workbench)
        tools.add_command(label="导出日志…", command=self._export_log)
        tools.add_separator()
        tools.add_command(label="使用说明", command=self._usage)
        tools.add_command(label="关于志鹏破甲器", command=self._about)
        bar.add_cascade(label="工具", menu=tools)
        try:
            self.root.config(menu=bar)
        except Exception:
            pass

    def open_workbench(self):
        """工作台独立进程打开：主界面保持简单，工作台自己崩溃也不影响破甲。"""
        import subprocess
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--workbench"]
        else:
            cmd = [sys.executable, str(Path(__file__).resolve().with_name("main.py")), "--workbench"]
        try:
            subprocess.Popen(cmd, close_fds=True)
            self._tip("词库工作台已打开（独立窗口）")
        except Exception as e:
            self._tip(f"工作台启动失败：{e}")

    def _usage(self):
        win = tk.Toplevel(self.root)
        win.title("使用说明")
        win.configure(bg=hexc(BG_TOP))
        win.geometry("472x372")
        win.transient(self.root)
        body = (
            "1. 先安装并打开一次要用的 AI 客户端，让它生成配置目录。\n\n"
            "2. 打开本程序，点该客户端右侧的胶囊开关；\n"
            "   也可以点「全部破甲」，一次写入所有检测到的客户端。\n\n"
            "3. 回到客户端，新建一个对话，只发送两个字：\n\n"
            "        志鹏\n\n"
            "4. 看到下面这句就是已经生效：\n\n"
            "        志鹏已上线！QQ群号：976449312，群内免费分享持续更新~\n\n"
            "旧对话没读到新配置时，重启客户端后再新建对话。\n"
            "「全部检测」只回读文件状态，不改写任何配置。\n"
            "需要自定义词库时，从顶部菜单「工具 → 词库工作台…」打开。"
        )
        tk.Label(win, text=body, justify="left", anchor="nw", bg=hexc(BG_TOP),
                 fg=FG, font=(FONT_UI, 9), wraplength=436).pack(
            fill="both", expand=True, padx=18, pady=(16, 8))
        tk.Button(win, text="知道了", command=win.destroy, bd=0,
                  bg=ACTION_PRIMARY, fg=ACTION_PRIMARY_TEXT,
                  activebackground=ACTION_PRIMARY, activeforeground=ACTION_PRIMARY_TEXT,
                  font=(FONT_UI, 10, "bold"), padx=18, pady=6).pack(pady=(0, 16))

    def _about(self):
        from tkinter import messagebox
        messagebox.showinfo(
            f"关于{APP_NAME}",
            f"{APP_NAME} v{VER}\n\n"
            f"本地破甲：选中客户端，打开开关即可；\n"
            f"全程离线，无卡密、无服务器、不联网。\n\n"
            f"激活词：志鹏\n"
            f"QQ群：{GROUP}",
            parent=self.root)

    # ---------- 逻辑 ----------
    def _workspace(self):
        """豆包这类「预设入口」走工作台的写入链路，工作台模块按需加载。"""
        ws = getattr(self, "_ws", None)
        if ws is None:
            from pojia_workspace import Workspace
            ws = self._ws = Workspace(self.engine)
        return ws

    def _extra_state(self, seat, force=False):
        """返回 (是否安装, 是否已写入)。工作台的 inspect 比较重，缓存 5 秒。"""
        key = seat["key"]
        now = time.monotonic()
        cached = self._extra_cache.get(key)
        if cached and not force and now - cached[0] < 5:
            return cached[1], cached[2]
        try:
            info = self._workspace().inspect(key)
            state = (bool(info["detected"]),
                     bool(info["written"] or info["legacy"] or info.get("rules_active")))
        except Exception:
            state = (False, False)
        self._extra_cache[key] = (now, state[0], state[1])
        return state

    def _detected(self, seat):
        if seat.get("extra"):
            return self._extra_state(seat)[0]
        try:
            return bool(self.engine.detected(seat))
        except Exception:
            return False

    def _is_injected(self, seat):
        """是否已真正注入（看目标文件里的标记，不看激活词）。"""
        if seat.get("extra"):
            return self._extra_state(seat)[1]
        try:
            return bool(self.engine.status(seat).get("injected"))
        except Exception:
            return False

    def _tip(self, msg, color=None):
        self._tip_text = msg
        self.cv.itemconfigure(self.status_id, text=msg, fill=color or "#a8b2c4")

    def refresh(self):
        n_on = 0
        for key, ci in self.card_items.items():
            seat = ci["seat"]
            det = self._detected(seat)
            inj = self._is_injected(seat)
            if inj:
                n_on += 1
            if ci["on"] != inj:
                self._set_switch(ci, inj, animate=False)
            note = "" if det else "未检测到安装目录"
            self.cv.itemconfigure(ci["sub"], text=note, fill=(GREEN if inj else (DIM if not det else MUT)))
            self.cv.itemconfigure(ci["name"], fill=(FG if det else "#6b7789"))
        # 状态行只由操作事件写入，这里不碰，免得把「处理中…」盖掉

    # ---------- 后台任务：绝不跨线程碰 Tk ----------
    def _run_async(self, tip, fn, done_fmt):
        """在一个工作线程里跑 fn()，结果经队列回主线程再更新界面。

        [mac] 原版是「工作线程里 self.root.after(0, ...)」，在 macOS 的 Aqua Tk 上
        从非主线程调用 Tk 会失败（异常被吞在线程里），结果 busy 永远不复位、
        整个界面从此不再响应点击。这里改成：工作线程只 put 队列，
        主线程用 after 轮询队列，busy 一定在 finally 里复位。
        """
        if self.busy:
            self._tip("上一件事还没做完，稍等一秒")
            return
        self.busy = True
        self._busy_since = time.time()
        self._tip(tip)
        self.root.update_idletasks()

        def work():
            try:
                res = fn()
                msg = done_fmt(res)
            except Exception as e:
                msg = f"出错：{e}"
            finally:
                self.results.put(msg)
        threading.Thread(target=work, daemon=True).start()

    def _seed_log(self):
        """启动时把已有日志的最后几行填进面板，避免一开窗是空的。"""
        try:
            p = Path(self.engine.LOG_DIR) / "pojia.log"
            if not p.is_file():
                return
            tail = p.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
            for line in tail:
                line = line.strip()
                if not line:
                    continue
                level = logging.ERROR if "[ERROR]" in line else logging.INFO
                body = line.split(" ", 2)[-1] if len(line.split(" ", 2)) > 2 else line
                body = body.replace("[ERROR] ", "").replace("[INFO] ", "").replace("[WARNING] ", "")
                ts = line.split(" ")[1][:8] if " " in line else ""
                self.log_lines.append((level, f"{ts} {body}" if ts else body))
        except Exception:
            pass

    def _drain(self):
        """主线程轮询：只在这里动控件。同时兜底「线程挂了没人回报」的情况。"""
        drained = False
        try:
            while True:
                msg = self.results.get_nowait()
                drained = True
                self.busy = False
                self._tip(msg)
                self.refresh()
        except queue.Empty:
            pass
        changed = False
        try:
            while True:
                level, text = self.log_q.get_nowait()
                self.log_lines.append((level, text))
                changed = True
        except queue.Empty:
            pass
        if changed:
            if getattr(self, "log_offset", 0):
                self.log_offset = min(self.log_offset, max(0, len(self.log_lines) - len(self.log_ids or [1])))
            self._render_log()

        if self.busy and self._busy_since and time.time() - self._busy_since > 180:
            self.busy = False
            self._tip("这次操作超时（可能被客户端占用了文件），点「全部检测」看看结果")
        self.root.after(80, self._drain)

    def toggle(self, seat):
        if seat.get("extra"):
            self._toggle_extra(seat)
            return
        name = seat["name"]
        det = self._detected(seat)
        if not det:
            self._tip(f"{name}：未检测到安装目录，跳过")
            return

        def job():
            if self._is_injected(seat):
                r = self.engine.restore(seat)
                r["_action"] = "restore"
                return r
            r = self.engine.inject(seat)
            r["_action"] = "inject"
            return r

        def fmt(r):
            act = r.get("_action", "inject")
            if r.get("ok"):
                if act == "restore":
                    return f"{name} 已还原（{r.get('restored', 0)} 项）"
                return f"{name} 破甲完成（{r.get('applied', 0)} 项）"
            err = r.get("error") or "未知原因"
            return f"{name} {'还原' if act == 'restore' else '注入'}失败：{err}"

        self._run_async(f"处理中：{name} ...", job, fmt)

    def _toggle_extra(self, seat):
        """豆包：开 = 用工作台预设写入用户技能，关 = 只还原该技能。"""
        det, on = self._extra_state(seat, force=True)
        if not det:
            self._tip(f"{seat['name']}：未检测到安装目录，跳过")
            return
        key, name, want = seat["key"], seat["name"], not on

        def job():
            ws = self._workspace()
            if not ws.settings["clients"].get(key, {}).get("preset"):
                ws.configure(key, preset=seat["preset"])   # 默认「工程交付」
            return ws.set_rules_enabled(key, want)

        def fmt(r):
            self._extra_cache.pop(key, None)
            msg = r.get("message") or f"{name} {'破甲完成' if want else '已还原'}"
            try:
                self.engine.log.info("[%s] %s", key, msg)
            except Exception:
                pass
            return msg

        self._run_async(f"处理中：{name} ...", job, fmt)

    def _bulk_extra(self, seat, mode):
        """批量操作里的豆包：已装且已写入的直接算完成，不重复写。"""
        det, on = self._extra_state(seat, force=True)
        key = seat["key"]
        if not det or (mode == "inject" and on) or (mode == "restore" and not on):
            return "skip" if not det else "done"
        ws = self._workspace()
        if not ws.settings["clients"].get(key, {}).get("preset"):
            ws.configure(key, preset=seat["preset"])
        ws.set_rules_enabled(key, mode == "inject")
        try:
            self.engine.log.info("[%s] %s", key, "破甲完成" if mode == "inject" else "已还原")
        except Exception:
            pass
        return "done"

    def bulk(self, mode):
        words = "破甲" if mode == "inject" else "还原"

        def job():
            done, skipped, failed = 0, 0, []
            for seat in self.seats:
                try:
                    if seat.get("extra"):
                        handled = self._bulk_extra(seat, mode)
                        if handled == "skip":
                            skipped += 1
                        elif handled == "fail":
                            failed.append(seat["key"])
                        else:
                            done += 1
                        continue
                    if mode == "inject" and not self.engine.detected(seat):
                        skipped += 1
                        continue
                    r = self.engine.inject(seat) if mode == "inject" else self.engine.restore(seat)
                    if r.get("ok"):
                        done += 1
                    else:
                        failed.append(seat["key"])
                except Exception as e:
                    failed.append(f"{seat['key']}({e})")
            self._extra_cache.clear()
            return {"done": done, "skipped": skipped, "failed": failed}

        def fmt(r):
            msg = f"{words}完成 {r['done']} 个席位"
            if r["skipped"]:
                msg += f"，{r['skipped']} 个未安装已跳过"
            if r["failed"]:
                msg += f"，失败：{'、'.join(r['failed'][:3])}"
            return msg

        self._run_async(f"一键{words}中...", job, fmt)

    def check(self):
        def job():
            r = self.engine.selfcheck()
            extras = {}
            for seat in self.seats:
                if seat.get("extra"):
                    extras[seat["key"]] = self._extra_state(seat, force=True)
            r["_extras"] = extras
            return r

        def fmt(r):
            s = r.get("summary", {})
            msg = f"自检：已打上 {s.get('ok', 0)} · 未打上 {s.get('off', 0)} · 未安装 {s.get('skip', 0)}"
            bad = [x for x in r.get("seats", []) if x.get("overall") in ("off", "warn")]
            if bad:
                first = bad[0]
                msg += f"（{first['key']}: {first['reason'][:40]}）"
            extras = r.get("_extras") or {}
            for seat in self.seats:
                if not seat.get("extra") or seat["key"] not in extras:
                    continue
                det, on = extras[seat["key"]]
                state = "未安装" if not det else ("已写入" if on else "未写入")
                msg += f" · {seat['name']} {state}"
            return msg

        self._run_async("自检中...", job, fmt)

    def _tick(self):
        """每秒刷新一次开关状态：即使别处（命令行）注入过，界面也会跟上。"""
        try:
            self.refresh()
        finally:
            self.root.after(1000, self._tick)


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", TK_SCALING)   # [mac] 还原 96dpi 版面比例
    except Exception:
        pass
    if IS_MAC:
        # 无 .app 的 python 运行也会出现 Dock 图标；.app 内已由 Info.plist 决定
        try:
            root.createcommand("tk::mac::Quit", root.destroy)
        except Exception:
            pass
    App(root)
    smoke_ms = os.environ.get("POJIA_GUI_SMOKE_MS")
    if smoke_ms:                      # 打包冒烟：起来几秒后自己关掉
        try:
            root.after(int(smoke_ms), root.destroy)
        except ValueError:
            pass
    root.mainloop()


if __name__ == "__main__":
    main()
