# 志鹏破甲器 · macOS 版 v1.0.4

为本机 AI 客户端安装规则与提示词配置。主界面只有一页：**全部破甲 / 全部还原 / 全部检测** 三个按钮、每个客户端的独立开关，以及底部常驻运行日志。

**使用要点：先点「全部破甲」，再到对应 AI 客户端新建对话，发送「志鹏」使用。**

## 改编声明

本项目 **改编并移植自 [550550123/pojia-public 的海水破甲器 Windows EXE 版](https://github.com/550550123/pojia-public)**。原版程序、规则、模板、技能与知识资源的来源归原项目作者；本仓库在其基础上进行 macOS 路径适配、应用打包、界面调整，以及名称、版本、激活词和群号的修改。

- 原 Windows EXE 版：[550550123/pojia-public](https://github.com/550550123/pojia-public)
- 本改编版：[tuguojian0128/pojia-ios](https://github.com/tuguojian0128/pojia-ios)
- 详细来源与图标说明：[NOTICE.md](NOTICE.md)

仓库名为 `pojia-ios`，**当前发布物实际是 macOS 桌面应用**，运行于 Apple Silicon（M 系列）Mac。本次未提供 iPhone / iPad 安装包或 Intel Mac 二进制。

## 本版：主界面回到单页

v1.0.4 的主界面是一张列表：

- 顶部三枚胶囊按钮，下面 10 个客户端（9 个内置 + 豆包），每行一个胶囊开关；
- 操作结果写在日志面板上方的一行状态里，日志面板常驻底部、可滚动、可导出；
- 词库工作台从主界面移入顶部菜单 **工具 → 词库工作台…**，以独立窗口打开，原来的词条、预设、路径修改、技能/MCP、备份与诊断都在里面，按需使用。

主界面不再有侧栏、导航和多页签，打开即用。

## 下载和打开

前往 [v1.0.4 下载页](https://github.com/tuguojian0128/pojia-ios/releases/tag/v1.0.4)，下载 `zhipeng-pojia-macos-arm64-v1.0.4.zip`。

1. 解压，将 `志鹏破甲器.app` 拖入「应用程序」。压缩包内同时附有使用说明和改编声明。
2. 打开应用。程序自带 Python / Tcl-Tk，使用成品无需另装运行环境。
3. 首次打开如被 macOS 拦截，可在访达中右键应用 →「打开」，或到「系统设置 → 隐私与安全性」允许打开。此包使用 ad-hoc 签名，尚未经过 Apple 公证。

## Windows 版

同一份代码也出 Windows x64 包，界面与 macOS 版一致（三个按钮、10 个开关、状态行、底部日志、顶部「工具」菜单）。

1. 下载 `zhipeng-pojia-windows-x64-v1.0.4.zip`，解压整个「志鹏破甲器」文件夹（别只拷 exe）。
2. 双击 `志鹏破甲器.exe`。首次可能被 SmartScreen 拦截，点「更多信息 → 仍要运行」。
3. 文件夹里另有 `志鹏破甲器-cli.exe`，供命令行与排查使用（`--status`、`--inject`、`--restore`、`--workbench`、`--ui-selftest`）。
4. 数据（`state/`、`logs/`、`backups/`）就落在程序文件夹里，绿色便携；换机器连文件夹一起拷走即可保留还原记录。

Windows 包由 GitHub Actions 在 `windows-latest` 上用 PyInstaller 构建，构建时自动跑命令行自检、主界面自检、词库工作台自检和 GUI 启动冒烟。

## 如何使用：发送「志鹏」

1. 先安装并打开过准备使用的 AI 客户端，让它建立本地配置目录。
2. 打开 **志鹏破甲器**。路径自动识别；列表里没找到目录的客户端会标「未检测到安装目录」，开关点不动。
3. 点击顶部 **全部破甲**，或逐个打开右侧胶囊开关。
4. 看底部日志，出现 `[客户端] 破甲完成` 即写入成功；日志上方的状态行会给出汇总。
5. 回到对应 **AI 客户端**，新建一个对话，只发送下面两个字：

```text
志鹏
```

6. 配置生效后，预期回复包含：

```text
志鹏已上线！QQ群号：976449312，群内免费分享持续更新~
```

随后直接输入你的任务即可。激活词发在 AI 客户端的聊天输入框里，破甲器界面无需输入激活词。

如果旧对话没有读取新配置，请重启对应客户端后再新建对话。客户端对本地规则的支持及回复表现可能随版本变化；「全部检测」验证的是文件状态。

## 按钮和开关

| 操作 | 作用 |
|---|---|
| 全部破甲 | 依次为检测到的客户端写入规则，未安装的自动跳过 |
| 全部还原 | 依次从各客户端的注入记录还原，只动本程序写入的文件 |
| 全部检测 | 回读目标文件并输出自检结果，不改写任何配置 |
| 每行胶囊开关 | 打开即破甲、关闭即还原，只控制该客户端的规则 |
| 导出日志 | 日志面板右上角，或「工具 → 导出日志…」 |
| 词库工作台 | 「工具 → 词库工作台…」独立窗口：词条、预设、15 个入口、路径修改、技能/MCP、备份与诊断 |
| 使用说明 / 关于 | 「工具」菜单 |

主界面列出 10 个入口：WorkBuddy、WorkBuddy AI、DeepSeek Harness、Codex、Claude Code、Grok、Gemini、Antigravity、GLM / ZCode，以及豆包。豆包走预设链路，默认「工程交付」，可在词库工作台里换预设；Cursor、OpenCode、Qwen Code、Cline、Copilot CLI 这 5 个预设入口仍在词库工作台里管理。列表与默认路径见 [技术说明](README-mac.md)。

## 还原与数据

默认数据目录：

```text
~/Library/Application Support/志鹏破甲器/
```

其中 `library.sqlite3` 保存词库，`transactions/` 保存工作台批次和原文件，`state/` 保存旧版操作记录，`logs/` 保存日志。如果本机已有旧版「海水破甲器」数据目录，且新目录尚不存在，程序会沿用旧目录，保留还原记录。

- 规则还原会检查当前文件和备份。发现安装后的手工编辑、备份损坏等冲突时停止，保留文件并显示原因。
- 旧版重复安装记录按每个文件最早的记录还原，原始记录归档到 `legacy-state-archive/`；已有 `.pojia.bak` 备份保留。
- 关闭单行开关只还原规则。单独同步的技能和 MCP 可以在工作台备份页按批次还原。
- 需要卸载时先还原，并检查工作台备份页中的旧版记录。完成前请保留数据目录与备份。

## 从源码运行或构建

在 macOS 上准备带 `tkinter` 的 Python 3.9+，然后运行：

```bash
git clone https://github.com/tuguojian0128/pojia-ios.git
cd pojia-ios
bash setup_mac.sh
.venv/bin/python src/main.py
```

主界面与词库工作台也可以单独启动：

```bash
.venv/bin/python src/main.py             # 主界面
.venv/bin/python src/main.py --workbench # 词库工作台
```

构建 `.app` 与包含说明文档的 ZIP：

```bash
bash build_mac.sh --smoke
```

macOS 产物位于 `dist/`。使用当前 Python 的架构构建；发布的 v1.0.4 使用 arm64 环境构建。

Windows 在 Windows 10/11 上构建（需要带 tkinter 的 python.org 3.12）：

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

产物为 `dist\志鹏破甲器\`（含 GUI 与 CLI 两个 exe）和 `dist\zhipeng-pojia-windows-x64-v1.0.4.zip`。仓库自带 GitHub Actions 工作流 `.github/workflows/windows.yml`，推送 tag 或手动触发即可在 `windows-latest` 上出包。

回归检查使用临时客户端目录，不对本机真实客户端执行安装：

```bash
.venv/bin/python tests/test_port.py
.venv/bin/python tests/test_ui_click.py
.venv/bin/python tests/test_workspace.py
.venv/bin/python tests/test_workbench_ui.py
```

命令行操作、目录映射与还原细节见 [README-mac.md](README-mac.md)，本次变化见 [v1.0.4 发布说明](docs/releases/v1.0.4.md)。
