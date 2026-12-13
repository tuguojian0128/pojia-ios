# -*- coding: utf-8 -*-
"""志鹏破甲器 v1.0.3 · macOS 入口。

界面结构对齐 v1.0.3 版式：
  · 双击 / 不带参数      → 打开主界面（pojia_ui：三按钮 + 客户端开关 + 运行日志）
  · --workbench          → 打开词库工作台（pojia_workbench，高级功能）
  · 其它参数（命令行）    → 走引擎 CLI（--status / --inject / --restore / ...）

用法示例：
  志鹏破甲器.app                 图形界面
  ./志鹏破甲器 --workbench       词库工作台
  ./志鹏破甲器 --status          只读检测全部席位
  ./志鹏破甲器 --inject --all --word 志鹏
  ./志鹏破甲器 --restore --all --word 志鹏
  ./志鹏破甲器 --selfcheck       逐目标回读的自检（只读）
  ./志鹏破甲器 --ui-selftest     在临时目录里模拟点击，验证界面链路（打包后验收用）
"""
from __future__ import annotations

import sys


def _utf8_streams() -> None:
    """Windows 控制台默认 cp936/cp1252，中文输出会直接抛 UnicodeEncodeError。

    冻结成 exe 后 stdout 可能是 None（windowed 版），这两种情况都要兜住。
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None) -> int:
    _utf8_streams()
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--workbench"]:
        import pojia_workbench
        pojia_workbench.main()
        return 0
    if args[:1] == ["--workbench-selftest"]:
        import workbench_test
        return workbench_test.run()
    if args[:1] == ["--workspace-status"]:
        import json
        import pojia_engine
        from pojia_workspace import Workspace
        print(json.dumps(Workspace(pojia_engine).diagnose(), ensure_ascii=False, indent=2))
        return 0
    if args[:1] == ["--ui-selftest"]:
        # 打包后在 .app 里自检「点开关 / 点按钮」整条链路（夹具目录，不碰真实客户端）
        import uitest
        return uitest.run()
    if args:
        import pojia_engine
        return pojia_engine.main(args)
    import pojia_ui
    pojia_ui.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
