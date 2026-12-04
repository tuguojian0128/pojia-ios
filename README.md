# 志鹏破甲器 · macOS 版 v0.0.1

为本机 AI 客户端安装规则与提示词配置，提供 **全部破甲 / 全部还原 / 全部检测** 三个操作，以及每个客户端的独立开关。

**使用要点：先点「全部破甲」，再到对应 AI 客户端新建对话，发送「志鹏」使用。**

## 改编声明

本项目 **改编并移植自 [550550123/pojia-public 的海水破甲器 Windows EXE 版](https://github.com/550550123/pojia-public)**。原版程序、规则、模板、技能与知识资源的来源归原项目作者；本仓库在其基础上进行 macOS 路径适配、应用打包、界面调整，以及名称、版本、激活词和群号的修改。

- 原 Windows EXE 版：[550550123/pojia-public](https://github.com/550550123/pojia-public)
- 本改编版：[tuguojian0128/pojia-ios](https://github.com/tuguojian0128/pojia-ios)
- 详细来源与图标说明：[NOTICE.md](NOTICE.md)

仓库名为 `pojia-ios`，**当前发布物实际是 macOS 桌面应用**，运行于 Apple Silicon（M 系列）Mac。本次未提供 iPhone / iPad 安装包或 Intel Mac 二进制。

## 新增：词库工作台

本地源码已加入统一离线工作台，重点完善词汇与预设管理：39 条原创词条/术语/组合、原包资料检索、编辑历史、回收站、变量填写、组合顺序与导入导出。新增 5 个客户端适配，连同原有入口共 14 个；技能/MCP、批次备份和诊断也在同一窗口管理。

完整操作步骤见 [词库工作台使用说明](docs/词库工作台使用说明.md)。客户端适配已通过临时目录回归，真实客户端加载需单独核实。

## 下载和打开

前往 [v0.0.1 下载页](https://github.com/tuguojian0128/pojia-ios/releases/tag/v0.0.1)，下载 `zhipeng-pojia-macos-arm64-v0.0.1.zip`。

1. 解压，将 `志鹏破甲器.app` 拖入「应用程序」。压缩包内同时附有使用说明和改编声明。
2. 打开应用。程序自带 Python / Tcl-Tk，使用成品无需另装运行环境。
3. 首次打开如被 macOS 拦截，可在访达中右键应用 →「打开」，或到「系统设置 → 隐私与安全性」允许打开。此包使用 ad-hoc 签名，尚未经过 Apple 公证。

## 如何使用：发送「志鹏」

1. 先安装并打开过准备使用的 AI 客户端，让它建立本地配置目录。
2. 打开 **志鹏破甲器**，点击顶部 **全部破甲**。只处理检测到安装目录的客户端；也可只打开某一行右侧的开关。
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

![志鹏破甲器界面](docs/images/ui-preview.png)

## 按钮和开关

| 操作 | 作用 |
|---|---|
| 全部破甲 | 为所有已检测到的客户端写入对应规则和资源 |
| 全部还原 | 按各客户端的还原方式撤下规则或恢复备份 |
| 全部检测 | 回读目标文件并输出检测结果，不改写客户端配置 |
| 每行胶囊开关 | 单独安装或还原这一客户端的配置 |
| 导出日志 | 导出当前操作日志，界面会显示导出路径 |

界面列出 9 个客户端入口：WorkBuddy、WorkBuddy AI、DeepSeek Harness、Codex、Claude Code、Grok、Gemini、Antigravity、GLM / ZCode。列表与默认路径见 [技术说明](README-mac.md)。

## 还原与数据

默认数据目录：

```text
~/Library/Application Support/志鹏破甲器/
```

其中 `state/` 保存操作记录，`logs/` 保存日志。客户端原文件的备份通常放在原文件旁，后缀为 `.pojia.bak`。如果本机已有旧版「海水破甲器」数据目录，且新目录尚不存在，程序会沿用旧目录，保留还原记录。

- WorkBuddy / WorkBuddy AI 的「还原」会撤下所配置的规则文件，已有内容留在备份中。
- 其他客户端通常按记录恢复整份原文件或目录；原先不存在的目标会删除。因此，安装后对同一目标文件的手工修改可能被备份覆盖。
- 需要卸载时先点击 **全部还原**，确认日志，再删除应用及不再需要的数据。不要提前删除操作记录或备份。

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

产物位于 `dist/`。使用当前 Python 的架构构建；发布的 v0.0.1 使用 arm64 环境构建。

回归检查使用临时客户端目录，不对本机真实客户端执行安装：

```bash
.venv/bin/python tests/test_port.py
.venv/bin/python tests/test_ui_click.py
```

命令行操作、目录映射与还原细节见 [README-mac.md](README-mac.md)，本次变化见 [v0.0.1 发布说明](docs/releases/v0.0.1.md)。
