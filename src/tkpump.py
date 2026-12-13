# -*- coding: utf-8 -*-
"""Tk 事件泵：给自检脚本替代 root.update()。

为什么不用 update()：macOS 上进程不是前台 App 时，窗口服务器会持续投递
事件，update() 要等队列空，等不到就永远不返回（表现是自检卡死）。
mainloop() 没有这个问题，但自检需要「处理完积压事件就继续跑」。
这里用带时间预算的 dooneevent 循环，效果接近 update()，又保证一定返回。
"""
from __future__ import annotations

import time

import tkinter as tk

_FLAGS = tk._tkinter.ALL_EVENTS | tk._tkinter.DONT_WAIT


def pump(root, budget: float = 0.25) -> None:
    """处理当前积压的 Tk 事件，最多耗 budget 秒。"""
    try:
        end = time.monotonic() + budget
        while True:
            root.update_idletasks()
            if not root.tk.dooneevent(_FLAGS):
                return
            if time.monotonic() > end:
                return
    except Exception:
        # 窗口已经销毁时自检也要能收尾，不能把异常抛到主流程
        return
