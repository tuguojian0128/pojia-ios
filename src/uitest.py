# -*- coding: utf-8 -*-
"""打包后自检：在 .app 里驱动开关和按钮，验证点击绑定 + 线程回传都正常。

为什么需要它：源码层测试跑的是 .py，用户双击的是冻结后的 .app。
「点了没反应」这类 bug 只有把 UI 真正拉起来、走一遍同一条链路、看 busy 会不会复位才测得出来。

注意：Canvas 图元的点击命中依赖真实指针位置，合成事件在非前台进程里不稳定，
所以这里先断言图元上确实绑了 <Button-1>，再调用绑定所指向的同一个方法。

用法（不会碰真实客户端，全部在临时目录里跑）：
    志鹏破甲器 --ui-selftest
退出码 0 = 通过。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path


def run() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pojia-ui-selftest-"))
    os.environ["POJIA_HOME"] = str(tmp / "home")

    import pojia_engine as engine

    fixtures = tmp / "fixtures"
    fixtures.mkdir(parents=True, exist_ok=True)
    cfg = engine.load_config()
    seats = engine.seats_of(cfg)
    for s in seats[:-1]:
        (fixtures / s["key"]).mkdir(parents=True, exist_ok=True)
    (fixtures / "doubao").mkdir(parents=True, exist_ok=True)

    engine.client_root = lambda e, target_root=None, root_override=None: fixtures / e["key"]

    import tkinter as tk
    from tkpump import pump as ui_pump
    import pojia_ui

    print(f"[selftest] 夹具：{fixtures}")
    root = tk.Tk()
    root.tk.call("tk", "scaling", pojia_ui.TK_SCALING)
    app = pojia_ui.App(root)
    ui_pump(root)

    fails = []

    def pump(seconds=10.0) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            ui_pump(root)
            if not app.busy:
                ui_pump(root)
                return True
            time.sleep(0.02)
        return False

    def tip() -> str:
        return app.cv.itemcget(app.status_id, "text")

    seat = seats[0]
    ci = app.card_items[seat["key"]]
    if not app.cv.tag_bind(ci["knob"], "<Button-1>"):
        fails.append("开关没有绑定点击事件")

    print(f"[selftest] 开关 {seat['key']}：注入 → 还原")
    app.toggle(ci["seat"])
    if not app.busy:
        fails.append("注入没有进入忙碌态（后台任务没启动）")
    if not pump():
        fails.append("注入后 busy 没复位（界面会卡在「处理中」）")
    print(f"[selftest] 提示：{tip()}")
    if "完成" not in tip():
        fails.append(f"提示不是注入结果：{tip()}")
    if not app.card_items[seat["key"]]["on"]:
        fails.append("开关没有变成「开」")

    app.toggle(ci["seat"])
    if not pump():
        fails.append("还原后 busy 没复位")
    print(f"[selftest] 提示：{tip()}")
    if "还原" not in tip():
        fails.append(f"提示不是还原结果：{tip()}")
    if app.card_items[seat["key"]]["on"]:
        fails.append("开关没有变回「关」")

    # 豆包走工作台预设链路，主界面同样要能开关
    doubao = next((s for s in app.seats if s.get("extra")), None)
    if doubao is None:
        fails.append("主界面没有豆包入口")
    else:
        dkey = doubao["key"]
        dci = app.card_items[dkey]
        if not app.cv.tag_bind(dci["knob"], "<Button-1>"):
            fails.append("豆包开关没有绑定点击事件")
        skill = fixtures / "doubao" / ".user_skills" / "zhipeng-pojia" / "SKILL.md"
        app.toggle(dci["seat"])
        if not pump():
            fails.append("豆包破甲后 busy 没复位")
        print(f"[selftest] 豆包提示：{tip()}")
        if "完成" not in tip():
            fails.append(f"豆包没有写入预设技能：{tip()}")
        if not skill.is_file():
            fails.append("豆包技能文件没有落盘")
        if not app.card_items[dkey]["on"]:
            fails.append("豆包开关没有变成「开」")
        app.toggle(dci["seat"])
        if not pump():
            fails.append("豆包还原后 busy 没复位")
        print(f"[selftest] 豆包提示：{tip()}")
        if "还原" not in tip() or skill.exists():
            fails.append("豆包关闭开关没有还原所安装的技能")
        if app.card_items[dkey]["on"]:
            fails.append("豆包开关没有变回「关」")

    # 第二颗按钮：全部检测（原版这里少了括号，是死按钮）
    button = None
    for it in app.cv.find_all():
        if app.cv.type(it) == "text" and app.cv.itemcget(it, "text") == "全部检测":
            button = it
            break
    if button is None:
        fails.append("找不到「全部检测」按钮")
    else:
        bound = any(app.cv.tag_bind(tag, "<Button-1>") for tag in app.cv.gettags(button))
        if not bound:
            fails.append("「全部检测」没有绑定点击事件")
        app.check()
        if not pump():
            fails.append("全部检测后 busy 没复位")
        print(f"[selftest] 全部检测提示：{tip()}")
        if "自检" not in tip():
            fails.append("全部检测按钮没有反应（绑定丢了）")

    imgs = [i for i in app.cv.find_all() if app.cv.type(i) == "image"]
    print(f"[selftest] 品牌图标：{len(imgs)} 个（缓存 {len(app._logo_cache)} 项）")
    if not imgs:
        print("[selftest] 提示：没找到 assets/logos/*.png，图标退回字母块")

    logs = list(app.log_lines)
    print(f"[selftest] 日志面板收到 {len(logs)} 条；最后一条：{logs[-1][1] if logs else '(空)'}")
    if not logs:
        fails.append("日志面板没收到任何记录")
    shown = [app.cv.itemcget(i, "text") for i in app.log_ids]
    if not any(shown):
        fails.append("日志面板没有渲染出文字")

    root.destroy()

    if fails:
        print("\n[selftest] 失败：")
        for f in fails:
            print("  -", f)
        return 1
    print("\n[selftest] 通过：开关注入/还原、全部检测都正常")
    return 0


if __name__ == "__main__":
    sys.exit(run())
