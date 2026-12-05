# 志鹏破甲器 · macOS 版 v1.0.2

为本机 AI 客户端安装规则与提示词配置，提供 **全部破甲 / 全部还原 / 全部检测** 三个操作，以及每个客户端的独立开关。

**使用要点：先点「全部破甲」，再到对应 AI 客户端新建对话，发送「志鹏」使用。**

## 改编声明

本项目 **改编并移植自 [550550123/pojia-public 的海水破甲器 Windows EXE 版](https://github.com/550550123/pojia-public)**。原版程序、规则、模板、技能与知识资源的来源归原项目作者；本仓库在其基础上进行 macOS 路径适配、应用打包、界面调整，以及名称、版本、激活词和群号的修改。

- 原 Windows EXE 版：[550550123/pojia-public](https://github.com/550550123/pojia-public)
- 本改编版：[tuguojian0128/pojia-ios](https://github.com/tuguojian0128/pojia-ios)
- 详细来源与图标说明：[NOTICE.md](NOTICE.md)

仓库名为 `pojia-ios`，**当前发布物实际是 macOS 桌面应用**，运行于 Apple Silicon（M 系列）Mac。本次未提供 iPhone / iPad 安装包或 Intel Mac 二进制。

## 新增：词库工作台

v1.0.2 提供统一离线工作台，重点完善词汇与预设管理：39 条原创词条/术语/组合、原包资料检索、编辑历史、回收站、变量填写、组合顺序与导入导出。连同豆包本地工作任务，共 15 个客户端入口；技能/MCP、批次备份和诊断也在同一窗口管理。客户端页采用紧凑布局，底部常驻运行日志。

完整操作步骤见 [词库工作台使用说明](docs/词库工作台使用说明.md)。客户端适配已通过临时目录回归，真实客户端加载需单独核实。

## 下载和打开

前往 [v1.0.2 下载页](https://github.com/tuguojian0128/pojia-ios/releases/tag/v1.0.2)，下载 `zhipeng-pojia-macos-arm64-v1.0.2.zip`。

1. 解压，将 `志鹏破甲器.app` 拖入「应用程序」。压缩包内同时附有使用说明和改编声明。
2. 打开应用。程序自带 Python / Tcl-Tk，使用成品无需另装运行环境。
3. 首次打开如被 macOS 拦截，可在访达中右键应用 →「打开」，或到「系统设置 → 隐私与安全性」允许打开。此包使用 ad-hoc 签名，尚未经过 Apple 公证。

## 如何使用：发送「志鹏」

1. 先安装并打开过准备使用的 AI 客户端，让它建立本地配置目录。
2. 打开 **志鹏破甲器**，路径默认自动识别，单击列表中的目录可修改。打开目标客户端右侧的开关；也可点击顶部 **全部破甲**，预览差异后确认写入。新增适配入口需先单击「预设」选择词库组合。
3. 查看底部日志，确认相应客户端显示完成。点击 **全部检测** 可以回读文件、检查规则是否写入。
4. 回到对应 **AI 客户端**，新建一个对话，只发送下面两个字：

```text
志鹏
```

5. 配置生效后，预期回复包含：

```text
志鹏已上线！QQ群号：976449312，群内免费分享持续更新~
```

随后直接输入你的任务即可。激活词发在 AI 客户端的聊天输入框里，破甲器界面无需输入激活词。

如果旧对话没有读取新配置，请重启对应客户端后再新建对话。客户端对本地规则的支持及回复表现可能随版本变化；「全部检测」验证的是文件状态。

## 按钮和开关

| 操作 | 作用 |
|---|---|
| 全部破甲 | 为检测到的客户端生成预览，确认后按客户端分别写入 |
| 全部还原 | 从最近的工作台批次开始还原；旧版记录在备份页检查还原 |
| 全部检测 | 回读目标文件并输出检测结果，不改写客户端配置 |
| 每行胶囊开关 | 打开即破甲、关闭即还原，只控制该客户端的规则 |
| 单击目录 / 预设 | 修改配置路径或打开客户端设置；支持恢复自动识别 |
| 复制日志 / 清空 | 复制运行日志，或清空面板显示；日志文件继续保留 |

界面列出 15 个客户端入口：WorkBuddy、WorkBuddy AI、DeepSeek Harness、Codex、Claude Code、Grok、Gemini、Antigravity、GLM / ZCode、Cursor、OpenCode、Qwen Code、Cline、Copilot CLI、豆包。豆包适用于本地工作任务：打开开关安装志鹏技能，重开工作任务后发送「志鹏」调用，普通聊天的加载情况未验证。列表与默认路径见 [技术说明](README-mac.md)。

## 还原与数据

默认数据目录：

```text
~/Library/Application Support/志鹏破甲器/
```

其中 `library.sqlite3` 保存词库，`transactions/` 保存工作台批次和原文件，`state/` 保存旧版操作记录，`logs/` 保存日志。如果本机已有旧版「海水破甲器」数据目录，且新目录尚不存在，程序会沿用旧目录，保留还原记录。

- 规则还原会检查当前文件和备份。发现安装后的手工编辑、备份损坏等冲突时停止，保留文件并显示原因。
- 旧版重复安装记录按每个文件最早的记录还原，原始记录归档到 `legacy-state-archive/`；已有 `.pojia.bak` 备份保留。
- 关闭单行开关只还原规则。单独同步的技能和 MCP 可以在备份页按批次还原。
- 需要卸载时先还原工作台批次，并检查备份页中的旧版记录。完成前请保留数据目录与备份。

## 从源码运行或构建

在 macOS 上准备带 `tkinter` 的 Python 3.9+，然后运行：

```bash
git clone https://github.com/tuguojian0128/pojia-ios.git
cd pojia-ios
bash setup_mac.sh
.venv/bin/python src/main.py
```

构建 `.app` 与包含说明文档的 ZIP：

```bash
bash build_mac.sh --smoke
```

产物位于 `dist/`。使用当前 Python 的架构构建；发布的 v1.0.2 使用 arm64 环境构建。

回归检查使用临时客户端目录，不对本机真实客户端执行安装：

```bash
.venv/bin/python tests/test_port.py
.venv/bin/python tests/test_ui_click.py
.venv/bin/python tests/test_workspace.py
.venv/bin/python tests/test_workbench_ui.py
```

命令行操作、目录映射与还原细节见 [README-mac.md](README-mac.md)，本次变化见 [v1.0.2 发布说明](docs/releases/v1.0.2.md)。
