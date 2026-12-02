# -*- coding: utf-8 -*-
"""macOS 移植回归：不碰真实客户端，全部在夹具目录里跑。

覆盖：
  A. 路径层：%USERPROFILE% / ~ / 反斜杠 dest 在 POSIX 上能正确落盘
  B. 九席位 inject → 自检 ok → restore → 内容回到原样
  C. 备份/回滚：overlay 席位覆盖前留 .pojia.bak，还原后原文件字节一致
  D. CLI 三种模式（--status / --selfcheck / --inject --restore --all）端到端
  E. GUI 冒烟：Tk 窗口能建起来并渲染 9 张卡片

跑法：python3 tests/test_port.py [-v]
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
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


# ---------------------------------------------------------------- 夹具
def build_fixtures(base: Path, engine) -> dict:
    """按席位造出「已安装客户端」的最小目录树，返回 key -> 原始文件内容。"""
    cfg = engine.load_config()
    originals = {}
    for e in engine.all_entries(cfg):
        key = e["key"]
        root = base / key
        root.mkdir(parents=True, exist_ok=True)
        for t in e.get("targets", []):
            dest = engine.dest_of(root, t)
            if t.get("kind") == "dir" or str(t["dest"]).endswith("/"):
                continue
            # 原版文件：内容带席位名，方便断言"还原回原样"
            content = f"# ORIGINAL {key} :: {t['dest']}\n原内容请勿丢失\n"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            originals[str(dest)] = content
    return originals


# ---------------------------------------------------------------- A. 路径层
def test_paths(engine):
    print("\n[A] 路径展开层")
    home = Path.home()
    check(engine._expand("%USERPROFILE%/.workbuddy") == home / ".workbuddy",
          "%USERPROFILE% 展开为 $HOME")
    check(engine._expand("~\u002f.claude") == home / ".claude", "~ 展开为 $HOME")
    check(str(engine._expand("%LOCALAPPDATA%\\X")) == str(home / "Library/Application Support/X"),
          "%LOCALAPPDATA% 映射到 ~/Library/Application Support")
    check(str(engine._expand("/Applications/Y")) == "/Applications/Y", "绝对路径原样保留")
    check(engine.norm_sep("rules\\01-core.md") == "rules/01-core.md",
          "dest 反斜杠归一为 /")
    cfg = engine.load_config()
    seat = next(s for s in cfg["seats"] if s["key"] == "workbuddy")
    check(seat["targets"][0]["dest"] == "rules/01-core.md", "clients.json 中 dest 已归一")
    check(seat["roots"][0].startswith("~"), "clients.json 中 root 用 ~ 表示")

    # 关键：反斜杠 dest 若未归一，Windows 下会被当路径分隔符而 mac 下只是一个怪文件名
    tmp = Path(tempfile.mkdtemp())
    root = tmp / "wb"
    d = engine.dest_of(root, {"dest": "rules\\02-crack.md"})
    check(d == root / "rules" / "02-crack.md",
          f"dest_of 把反斜杠目标拼成嵌套路径（{d.relative_to(root)}）")
    shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- B/C. 注入 + 还原
def test_inject_restore(engine, base: Path, originals: dict):
    print("\n[B] 九席位 注入 → 自检 → 还原")
    cfg = engine.load_config()
    seats = engine.seats_of(cfg)

    check(len(seats) == 9, f"席位数量 = {len(seats)}（clients.json seats）")

    for e in engine.all_entries(cfg):
        key = e["key"]
        r = engine.inject(e, target_root=base)
        check(r["ok"], f"[{key}] inject ok（applied={r.get('applied')} skipped={r.get('skipped')}）")

    rep = engine.selfcheck(target_root=base)
    s = rep["summary"]
    check(s["off"] == 0 and s["skip"] == 0,
          f"自检：全部已打上（ok={s['ok']} off={s['off']} skip={s['skip']}）")
    for seat_rep in rep["seats"]:
        if seat_rep["overall"] != "ok":
            print(f"      ! {seat_rep['key']}: {seat_rep['reason']}")

    # 覆盖前必须留备份（有原文件的席位）
    wb = next(x for x in seats if x["key"] == "dsh")
    dsh_agents = base / "dsh" / "AGENTS.md"
    check((base / "dsh" / "AGENTS.md.pojia.bak").is_file(),
          "overlay 席位注入前生成 .pojia.bak 备份")
    check("POJIA-FUSION:START" in dsh_agents.read_text(encoding="utf-8"),
          "overlay 席位目标已写入注入内容")

    # 还原
    for e in engine.all_entries(cfg):
        r = engine.restore(e, target_root=base)
        check(r.get("ok"), f"[{e['key']}] restore ok（restored={r.get('restored')} removed={r.get('removed')}）")

    print("\n[C] 还原后内容一致性")
    rules_keys = {e["key"] for e in seats if e.get("mode") == "rules"}
    bad, kept = [], 0
    for dest, content in originals.items():
        p = Path(dest)
        rel = p.relative_to(base)
        # rules 席位：还原语义 = 撤下规则（删除），原内容保存在 .pojia.bak
        if rel.parts[0] in rules_keys:
            bak = Path(str(p) + ".pojia.bak")
            if bak.is_file() and bak.read_text(encoding="utf-8", errors="replace") == content:
                kept += 1
            elif p.is_file():
                pass          # 仍是注入态，交由下面的 rules 断言
            else:
                bad.append(f"{rel} 既无回滚备份也不存在")
            continue
        if not p.is_file():
            bad.append(f"{rel} 不见了")
            continue
        got = p.read_text(encoding="utf-8", errors="replace")
        if got != content:
            bad.append(f"{rel} 内容不一致")
    check(not bad, f"非 rules 席位原文件字节级还原（{len(originals) - kept - len(bad)} 个校验）"
                   + ("" if not bad else f"：{bad[:3]}"))
    check(kept > 0, f"rules 席位原内容留在回滚备份里（{kept} 个）")
    check("POJIA-FUSION:START" not in dsh_agents.read_text(encoding="utf-8"),
          "还原后注入段已消失")

    # rules 席位还原后不应残留 md 之外的东西
    wbr = base / "workbuddy" / "rules"
    if wbr.is_dir():
        left = sorted(p.name for p in wbr.iterdir())
        check(all(n.endswith(".pojia.bak") for n in left),
              f"rules 席位还原后只剩回滚备份：{left[:3]}{'...' if len(left) > 3 else ''}")


# ---------------------------------------------------------------- D. CLI
def test_cli(base: Path):
    print("\n[D] CLI 端到端（子进程，模拟 .app 内执行）")
    env = dict(os.environ)
    env["POJIA_HOME"] = str(base / "_home")
    main_py = str(SRC / "main.py")

    def run(*args):
        return subprocess.run([sys.executable, main_py, *args], capture_output=True,
                              text=True, env=env, timeout=180)

    r = run("--status")
    check(r.returncode == 0, f"--status 退出码 0（{r.returncode}）")
    try:
        data = json.loads(r.stdout)
        check(len(data) == 9 and all("detected" in d for d in data), "--status 输出 9 条 JSON")
    except Exception as ex:
        check(False, f"--status JSON 可解析：{ex} :: {r.stdout[:200]}{r.stderr[:300]}")

    fx = str(base)
    r = run("--inject", "--all", "--word", "志鹏", "--target-root", fx)
    ok = r.returncode == 0 and '"ok": true' in r.stdout
    check(ok, f"--inject --all --word 志鹏 成功（{r.returncode}）")

    r = run("--selfcheck", "--target-root", fx)
    check(r.returncode == 0, f"--selfcheck 全绿（{r.returncode}）{'' if r.returncode == 0 else r.stdout[:400]}")

    r = run("--restore", "--all", "--word", "志鹏", "--target-root", fx)
    check(r.returncode == 0, f"--restore --all 成功（{r.returncode}）")

    r = run("--inject", "--all", "--word", "错的词", "--target-root", fx)
    check(r.returncode == 0 and '"ok": false' in r.stdout,
          "错误激活词被拒（注入不发生）")


# ---------------------------------------------------------------- E. GUI
def test_gui(engine):
    print("\n[E] GUI 冒烟（Tk 建窗 + 渲染）")
    try:
        import tkinter as tk
    except Exception as ex:
        check(False, f"tkinter 不可用：{ex}")
        return
    try:
        import pojia_ui
        root = tk.Tk()
        root.withdraw()
        try:
            root.tk.call("tk", "scaling", pojia_ui.TK_SCALING)
        except Exception:
            pass
        app = pojia_ui.App(root)
        root.update()
        n_cards = len(app.card_items)
        check(n_cards == len(app.seats), f"GUI 渲染 {n_cards} 张席位卡片")
        check(app.cv.winfo_exists() == 1, "Canvas 已创建")
        check(app.h <= pojia_ui.H, f"窗口高度自适应（{app.h} ≤ {pojia_ui.H}）")
        # 开关动画 / 圆角绘制不崩
        k = app.seats[0]["key"]
        app._set_switch(app.card_items[k], True, animate=False)
        app._set_switch(app.card_items[k], False, animate=False)
        root.update()
        check(True, "开关绘制与动画路径无异常")
        root.destroy()
    except Exception as ex:
        import traceback
        traceback.print_exc()
        check(False, f"GUI 冒烟失败：{ex}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="pojia-mac-test-"))
    os.environ["POJIA_HOME"] = str(tmp / "_home")
    print(f"夹具根目录：{tmp}")
    import pojia_engine as engine

    test_paths(engine)

    fixtures = tmp / "fixtures"
    originals = build_fixtures(fixtures, engine)
    test_inject_restore(engine, fixtures, originals)

    test_cli(fixtures)
    test_gui(engine)

    print("\n" + "=" * 60)
    if FAILS:
        print(f"\033[31m{len(FAILS)} 项失败 / {PASSES + len(FAILS)} 项\033[0m")
        for f in FAILS:
            print("  -", f)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    print(f"\033[32m全部通过：{PASSES} 项\033[0m")
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
