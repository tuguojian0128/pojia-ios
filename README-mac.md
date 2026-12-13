# 志鹏破甲器 · macOS 技术说明

版本 **1.0.4**。下载、安装和「新会话发送志鹏」的使用步骤见 [项目首页](README.md)，完整工作台操作见 [词库工作台使用说明](docs/词库工作台使用说明.md)。

本项目改编自 [550550123/pojia-public 的海水破甲器 Windows EXE 版](https://github.com/550550123/pojia-public)。macOS 适配与工作台建立在原版程序及资源之上，来源说明见 [NOTICE.md](NOTICE.md)。

## 入口与界面

v1.0.4 起，`src/main.py` 无参数时启动单页主界面（`pojia_ui`）；`--workbench` 启动词库工作台（`pojia_workbench`）；其它参数进入对应命令行或自检入口。

主界面（Canvas 自绘，430×840，按屏幕高度自适应）：

- 顶部「全部破甲 / 全部还原 / 全部检测」三枚胶囊按钮。
- 10 个入口逐行列出（9 个内置 + 豆包），每行图标、名称与独立胶囊开关：开即破甲、关即还原。豆包走工作台预设链路，默认「工程交付」，可在工作台换预设。
- 列表下方一行状态（最近一次操作结果），再往下是常驻日志面板：品牌、条数、导出按钮与多行日志，滚轮回翻。
- 顶部菜单「工具」：词库工作台、导出日志、使用说明、关于。

词库工作台（顶部菜单打开，独立进程）：

- 左侧切换客户端、词库、组合预设、技能与 MCP、备份与诊断。
- 15 个客户端入口，每行独立开关；路径默认自动识别，单击「目录」修改或恢复自动识别；单击「预设」打开设置弹窗。
- 底部常驻多行运行日志，支持滚动、复制和清空显示，错误使用醒目颜色；切换页面保留历史。
- 后台线程通过队列传递结果与日志，只有主线程调用 Tk。

客户端新会话中的激活词为 `志鹏`，群号为 `976449312`。独立开关只控制该客户端的规则；单独同步的技能与 MCP 在备份页按批次还原。

## 命令行

以下假定应用已放入「应用程序」：

```bash
CLI="/Applications/志鹏破甲器.app/Contents/MacOS/志鹏破甲器"

"$CLI" --help
"$CLI" --workspace-status
"$CLI" --status
"$CLI" --selfcheck
"$CLI" --inject --all --word 志鹏
"$CLI" --restore --all --word 志鹏
"$CLI" --inject --seat claude --word 志鹏
"$CLI" --restore --seat claude --word 志鹏
"$CLI" --export-log "$HOME/Desktop/pojia-logs/"
```

`--workspace-status` 输出当前 15 个工作台入口及批次诊断。`--status`、`--selfcheck`、`--inject`、`--restore` 保留旧引擎行为，针对原有 9 个客户端及其公共资源。`--selfcheck` 在存在应安装但未安装的文件时返回退出码 1。

`--root` 可覆盖旧引擎单个客户端目录，`--target-root` 用于临时夹具测试。`--gui` 保留旧版兼容界面；`--workbench` 打开词库工作台；双击应用或不带参数启动的是单页主界面。

## 客户端默认路径

原有入口来自 `src/clients.json`，新增入口来自 `src/pojia_workspace.py`。默认按候选目录与客户端环境变量自动识别；单击列表目录可保存自定义路径，也可恢复自动识别。设置弹窗保存预设时不会把自动识别路径固定为自定义路径。

| 客户端 | 主要目录 | 规则目标 |
|---|---|---|
| WorkBuddy | `~/.workbuddy` | 原包独立规则，或 `rules/pojia-preset.md` |
| WorkBuddy AI | `~/.workbuddy-ai` | 原包独立规则，或 `rules/pojia-preset.md` |
| DeepSeek Harness | `~/.dsh` | 原包配置与技能，或 `AGENTS.md` |
| Codex | `~/.codex` | `AGENTS.md` 标记块；支持 `CODEX_HOME` |
| Claude Code | `~/.claude` | `CLAUDE.md` 标记块 |
| Grok | `~/.grok` | `AGENTS.md` 标记块 |
| Gemini | `~/.gemini` | `GEMINI.md` 标记块 |
| Antigravity | `~/.gemini/antigravity` | 原包资源，或 `GEMINI.md` |
| GLM / ZCode | `~/.zcode` | `AGENTS.md` 标记块 |
| Cursor | `~/.cursor` | `rules/pojia.mdc` |
| OpenCode | `~/.config/opencode` | `AGENTS.md` |
| Qwen Code | `~/.qwen` | `QWEN.md` |
| Cline | `~/Documents/Cline` | `Rules/pojia.md` |
| Copilot CLI | `~/.copilot` | `copilot-instructions.md` |
| 豆包 | `~/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace` | `.user_skills/zhipeng-pojia/SKILL.md` |

5 个预设入口（Cursor / OpenCode / Qwen Code / Cline / Copilot CLI）需先在工作台选择词库预设；原有 9 个入口可选择「原包规则」；豆包在主界面即可开关，默认用「工程交付」。目录检测、文件写入和真实客户端加载分别核实；适配回归使用临时目录，尚未逐一验证所有真实客户端版本。

豆包另提供本地工作任务适配，默认选择「工程交付」预设，将组合写为带 name / description 元数据的用户技能。仅管理独立技能目录，保留其它用户技能和内置技能。普通聊天的加载未验证，详细接入证据见 [豆包适配说明](docs/adapters/doubao.md)。

## 数据与还原

可写数据默认放在：

```text
~/Library/Application Support/志鹏破甲器/
├── library.sqlite3        词库、编辑历史与回收站
├── workspace.json         客户端目录、预设和变量
├── mcp-drafts/            按客户端保存的 MCP 草稿
├── skills/                用户导入的技能
├── transactions/          每批原文件备份与清单
├── legacy-state-archive/  迁移还原前的旧版完整记录
├── state/                 旧版记录
└── logs/pojia.log          文件日志
```

`POJIA_HOME` 可以覆盖数据目录。若新目录不存在而旧的 `~/Library/Application Support/海水破甲器/` 已存在，则继续使用旧目录。

每次工作台写入按批次备份，记录文件权限和前后哈希，写入后回读核实。还原前检查当前文件和备份；存在手工编辑、缺失备份或后续批次时停止并报告原因。先还原较新的批次，再还原较旧的批次。

旧版安装可能有重复记录：按同一目标最早的记录恢复原始状态，原始记录完整归档到 `legacy-state-archive/`，已有 `.pojia.bak` 备份保留。不要在完成还原前清理数据目录或客户端备份。

运行日志面板最多保留 500 行，启动时读取最近 80 行文件日志；清空显示不删除日志文件。需要导出文件日志时可使用 `--export-log`。

## 构建与验证

```bash
bash setup_mac.sh
.venv/bin/python tests/test_workspace.py
.venv/bin/python tests/test_workbench_ui.py
.venv/bin/python tests/test_port.py
.venv/bin/python tests/test_ui_click.py
bash build_mac.sh --smoke
```

`setup_mac.sh` 建立 `.venv` 并安装 PyInstaller。构建打入 Python、Tcl-Tk、客户端配置、规则、原创词库和产品图标，修正版本信息后执行 ad-hoc 签名。产物为 `dist/志鹏破甲器.app` 与 `dist/zhipeng-pojia-macos-arm64-v1.0.4.zip`。

构建验证签名、CLI 状态读取、打包后的旧界面自检和工作台完整操作链。`--smoke` 额外启动 GUI 三秒，并通过窗口关闭链路正常退出。写入测试使用临时夹具目录。

ZIP 使用 `ditto` 保留应用符号链接与签名，同时包含 README、使用说明、改编声明和工作台文档。发布为 **arm64 / Apple Silicon Mac**；应用使用 ad-hoc 签名，未公证。Intel / universal2 需要相应架构的 Python / Tcl-Tk 环境重新构建。

## Windows 版

同一份源码另有 Windows x64 包：

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

`志鹏破甲器-windows.spec` 从同一份 Analysis 产出两个 EXE：`志鹏破甲器.exe`（windowed，GUI）和 `志鹏破甲器-cli.exe`（console，命令行与自检）。窗口化 EXE 没有控制台，脚本里要用 `-cli` 版本。冻结后数据目录取 `sys.executable` 所在文件夹（便携），资源仍从 `_MEIPASS` 读取。

`.github/workflows/windows.yml` 在 `windows-latest` 上出包：安装 Python 3.12 + PyInstaller，跑 `build_windows.ps1`（含 CLI `--status`、`--ui-selftest`、`--workbench-selftest`、GUI 3 秒冒烟），最后上传 `dist/zhipeng-pojia-windows-x64-v1.0.4.zip`。

## 源码目录

```text
src/main.py             程序入口
src/pojia_workbench.py   原生工作台与客户端管理
src/pojia_widgets.py     胶囊控件、导航与配色
src/pojia_log.py         线程安全的运行日志面板
src/pojia_extensions.py  技能与 MCP 管理
src/pojia_library.py     离线词库、组合与变量
src/pojia_workspace.py   预览、事务备份与还原
src/pojia_ui.py          主界面（三按钮 + 开关 + 日志）
src/pojia_engine.py      旧引擎、路径与 CLI
src/library_seed.json   原创词库初始内容
src/clients.json        原有客户端与目标配置
src/payloads/           上游规则、模板与知识资源
src/assets/logos/       客户端产品图标
src/workbench_test.py   打包后的工作台自检
tests/                 临时目录回归与界面检查
build_mac.sh            应用与 ZIP 构建脚本（macOS）
build_windows.ps1       Windows 构建脚本
src/tkpump.py           自检用 Tk 事件泵
```
