# -*- coding: utf-8 -*-
"""界面交互回归：真的用鼠标事件点开关 / 三按钮，验证「点了有反应、且会恢复可用」。

这个文件是给一个真实 bug 上的保险：
原版在**工作线程里调用 Tk**（`root.after(0, ...)`），macOS 的 Aqua Tk 上会静默失败，
结果注入其实成功了、但 busy 永不复位，界面永远停在「处理中」，之后所有点击都没反应
（用户看到的就是「这些开关都不能用」）。

跑法：python3 tests/test_ui_click.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
sys.path.insert(0, str(SRC))

FAILS: list[str] = []
PASSES = 0


def check(cond, msg):
    global PASSES
    if cond:
        PASSES += 1
        print(f"  \033[32mPASS\033[0m {msg}")
    else:
        FAILS.append(msg)
        print(f"  \033[31mFAIL\033[0m {msg}")


def pump(root, app, seconds=8.0):
    """跑事件循环直到 busy 复位（模拟真人等界面）。"""
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if not app.busy:
            root.update()
            return True
        time.sleep(0.02)
    return False


def tip(app):
    try:
        return app.cv.itemcget(app.status_id, "text")
    finally:
        pass


def click(root, app, x, y):
    app.cv.event_generate("<Button-1>", x=int(x), y=int(y))
    root.update()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pojia-ui-click-"))
    os.environ["POJIA_HOME"] = str(tmp / "home")
    import pojia_engine as engine

    fixtures = tmp / "fixtures"
    fixtures.mkdir(parents=True, exist_ok=True)
    # 只让前 8 个席位「已安装」，最后一个留着测「未检测到安装目录」的提示
    cfg = engine.load_config()
    installed = {s["key"] for s in engine.seats_of(cfg)[:-1]}
    for k in installed:
        (fixtures / k).mkdir(parents=True, exist_ok=True)

    def fake_root(e, target_root=None, root_override=None):
        return fixtures / e["key"]

    engine.client_root = fake_root

    import tkinter as tk
    import pojia_ui

    root = tk.Tk()
    # 不 withdraw：Canvas 的 event_generate 需要真实命中图元，隐藏窗口命中不稳定
    root.tk.call("tk", "scaling", pojia_ui.TK_SCALING)
    app = pojia_ui.App(root)
    root.update()

    seats = app.seats
    key = seats[0]["key"]
    ci = app.card_items[key]
    sx = int((ci["x1"] + ci["x2"]) / 2)
    sy = int((ci["y1"] + ci["y2"]) / 2)

    print("\n[1] 单席位开关：点一下注入、再点一下还原")
    click(root, app, sx, sy)
    ok = pump(root, app)
    check(ok, "第一次点击后 busy 复位（不再卡在「处理中」）")
    check("完成" in tip(app), f"提示显示注入结果：{tip(app)}")
    check(app.card_items[key]["on"] is True, "开关变成「开」")
    check(len(list((fixtures / key).rglob("*"))) > 0, "夹具里确实写入了文件")

    # 第二次点击 → 还原
    click(root, app, sx, sy)
    ok = pump(root, app)
    check(ok, "第二次点击后 busy 再次复位")
    check("还原" in tip(app), f"提示显示还原结果：{tip(app)}")
    check(app.card_items[key]["on"] is False, "开关变回「关」")

    print("\n[1b] 日志面板")
    n_logs = len(app.log_lines)
    shown = [app.cv.itemcget(i, "text") for i in app.log_ids]
    check(n_logs > 0, f"日志面板收到记录（{n_logs} 条）")
    check(any(shown), "日志面板渲染出了文字")
    check(any("破甲完成" in t for t in shown) or any("还原" in t for t in shown),
          f"面板里能看到刚才的操作：{shown[-1][:50] if shown else ''}")

    print("\n[1c] 日志面板的「导出日志」")
    before = set(Path(os.environ["POJIA_HOME"]).rglob("*.log"))
    app._export_log()
    root.update()
    after = set(Path(os.environ["POJIA_HOME"]).rglob("*.log"))
    new = after - before
    check(bool(new), f"点导出后生成了日志副本：{[p.name for p in new]}")
    check("导出" in tip(app) or "导出失败" in tip(app), f"提示：{tip(app)}")

    print("\n[2] 连续快速点两下：不会卡死，最终状态自洽")
    click(root, app, sx, sy)
    click(root, app, sx, sy)          # busy 期间的第二下应被忽略
    ok = pump(root, app)
    check(ok, "快速双击后 busy 仍能复位")
    time.sleep(0.1)
    root.update()
    on = app.card_items[key]["on"]
    injected = app.engine.status(seats[0]).get("injected")
    check(on == injected, f"开关状态与实际状态一致（开关={on} 实际={injected}）")

    print("\n[3] 未安装的席位：点一下给提示，不进 busy")
    missing = None
    for s in seats:
        if s["key"] not in installed:
            missing = s
            break
    if missing:
        ci2 = app.card_items[missing["key"]]
        click(root, app, int((ci2["x1"] + ci2["x2"]) / 2), int((ci2["y1"] + ci2["y2"]) / 2))
        check(app.busy is False, "未安装席位点击不进 busy")
        check("未检测到" in tip(app), f"提示说明原因：{tip(app)}")
    else:
        check(False, "夹具里应有未安装的席位（用来测提示）")

    print("\n[4] 三颗按钮")

    def button_center(label):
        """按按钮上的文字反查它的图元中心，比硬编码坐标可靠。"""
        for it in app.cv.find_all():
            if app.cv.type(it) == "text" and app.cv.itemcget(it, "text") == label:
                bb = app.cv.bbox(it)
                if bb:
                    return (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        raise AssertionError(f"找不到按钮：{label}")

    run_xy, back_xy, check_xy = (button_center("全部破甲"),
                                 button_center("全部还原"),
                                 button_center("全部检测"))
    print(f"  按钮坐标：运行={run_xy} 撤回={back_xy} 自检={check_xy}")

    click(root, app, *run_xy)               # 全部破甲
    ok = pump(root, app)
    check(ok, "全部破甲后 busy 复位")
    check("完成" in tip(app), f"全部破甲提示：{tip(app)}")
    n_on = sum(1 for s in seats if app.card_items[s["key"]]["on"])
    check(n_on >= 1, f"至少一个席位被打开（{n_on} 个）")

    click(root, app, *check_xy)             # 全部检测
    ok = pump(root, app)
    check(ok, "全部检测后 busy 复位")
    check("自检" in tip(app) and "已打上" in tip(app), f"自检提示成句：{tip(app)}")

    click(root, app, *back_xy)              # 全部还原
    ok = pump(root, app)
    check(ok, "全部还原后 busy 复位")
    n_on2 = sum(1 for s in seats if app.card_items[s["key"]]["on"])
    check(n_on2 == 0, f"撤回后全部关闭（剩 {n_on2} 个开着）")

    print("\n[5] 事件循环续命检查")
    t0 = time.time()
    while time.time() - t0 < 1.2:
        root.update()
        time.sleep(0.05)
    check(root.winfo_exists() == 1, "轮询 1.2 秒后窗口仍存活（after 链没断）")

    root.destroy()

    print("\n" + "=" * 60)
    if FAILS:
        print(f"\033[31m{len(FAILS)} 项失败 / {PASSES + len(FAILS)} 项\033[0m")
        for f in FAILS:
            print("  -", f)
        return 1
    print(f"\033[32m全部通过：{PASSES} 项\033[0m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
