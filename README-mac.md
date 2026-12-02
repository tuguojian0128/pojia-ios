# 志鹏破甲器 · macOS 技术说明

版本 **0.0.1**。日常下载、安装和「新会话发送志鹏」的使用步骤见 [项目首页](README.md)。

本项目改编自 [550550123/pojia-public 的海水破甲器 Windows EXE 版](https://github.com/550550123/pojia-public)。macOS 适配、界面和品牌调整建立在原版程序及资源之上，来源说明见 [NOTICE.md](NOTICE.md)。

## 入口与界面

`src/main.py` 无参数时启动当前 tkinter Canvas 界面；有参数时转入引擎命令行。

- 顶部：全部破甲、全部还原、全部检测，均使用胶囊形按钮。
- 客户端列表：9 行，各自带产品图标与胶囊形开关。
- 底部：操作反馈、实时日志、日志导出。首次打开时提示在客户端新会话发送「志鹏」。
- 后台线程仅执行文件操作，通过队列把结果交回 Tk 主线程，避免跨线程调用 Tk。
- 界面默认高度随屏幕收缩；可用 `POJIA_UI_HEIGHT` 指定高度以检查布局。

![界面预览](docs/images/ui-preview.png)

客户端新会话中的激活词为 `志鹏`，群号为 `976449312`。GUI 的安装开关直接执行文件安装；命令行安装和还原还需通过 `--word 志鹏` 参数。

## 命令行

以下假定应用已放入「应用程序」：

```bash
CLI="/Applications/志鹏破甲器.app/Contents/MacOS/志鹏破甲器"

"$CLI" --help
"$CLI" --status
"$CLI" --selfcheck
"$CLI" --inject --all --word 志鹏
"$CLI" --restore --all --word 志鹏
"$CLI" --inject --seat claude --word 志鹏
"$CLI" --restore --seat claude --word 志鹏
"$CLI" --export-log "$HOME/Desktop/pojia-logs/"
```

`--status` 列出全部 9 个客户端的 JSON 状态。`--selfcheck` 逐目标回读，存在应安装但未安装的文件时退出码为 1。

`--all` 在 CLI 中还会遍历配置中的公共资源项；GUI 的「全部破甲」针对列表中的客户端入口。`--root` 可覆盖单个客户端目录，`--target-root` 用于临时夹具测试。

双击应用或执行不带参数的入口打开当前界面；`--gui` 保留的是旧版兼容界面。

## 客户端默认路径

实际配置以 `src/clients.json` 的 `seats` 为准，`roots_mac` 处理 macOS 的额外候选位置。

| 客户端 | 主要目录 | 写入方式 |
|---|---|---|
| WorkBuddy | `~/.workbuddy` | rules：写入独立规则文件 |
| WorkBuddy AI | `~/.workbuddy-ai` | rules：写入独立规则文件 |
| DeepSeek Harness | `~/.dsh` | overlay：配置文件与技能目录 |
| Codex | `~/.codex` | marked：AGENTS.md 标记块，另附技能资源 |
| Claude Code | `~/.claude` | marked：CLAUDE.md 标记块 |
| Grok | `~/.grok` | marked：AGENTS.md 标记块 |
| Gemini | `~/.gemini` | marked：GEMINI.md 标记块 |
| Antigravity | `~/.gemini/antigravity` | overlay：规则、插件与技能目录 |
| GLM / ZCode | `~/.zcode` | marked：AGENTS.md 标记块 |

程序通过目录判断是否检测到客户端。未检测到时界面显示「未检测到安装目录」。

## 数据与还原行为

程序资源从源码目录或 PyInstaller 资源目录读取，可写数据默认放在：

```text
~/Library/Application Support/志鹏破甲器/
├── state/          操作记录及兼容的激活验证记录
├── logs/pojia.log  运行日志
├── logs/export/    GUI 导出的日志副本
└── backups/wbp/    可选深度补丁模块的备份
```

`POJIA_HOME` 可以覆盖数据目录。如果新目录不存在而旧的 `~/Library/Application Support/海水破甲器/` 已存在，则沿用旧目录。

安装前的普通文件/目录备份通常位于目标旁的 `.pojia.bak` 路径。还原按以下方式处理：

| 模式 | 安装 | 还原 |
|---|---|---|
| marked | 插入或替换 BEGIN / END 标记块，保留文件其余内容 | 根据记录恢复整份备份；原先不存在则删除目标 |
| overlay | 备份后复制文件或目录 | 根据记录恢复备份；原先不存在则删除目标 |
| rules | 写入独立规则文件 | 撤下对应规则文件，已有内容保留在备份中 |

标记块的安装是局部修改，但还原通常以整份备份为单位。对目标文件后续所做的手工编辑，可能在还原时被覆盖。`keep` 标记的自愈记录在还原时保留。不要在还原前删除 `state/` 或目标旁的备份。

## 构建与验证

```bash
bash setup_mac.sh
.venv/bin/python tests/test_port.py
.venv/bin/python tests/test_ui_click.py
bash build_mac.sh --smoke
```

`setup_mac.sh` 建立 `.venv` 并安装 PyInstaller。构建采用 onedir + BUNDLE，打入 Python、Tcl-Tk、客户端配置、规则资源和产品图标；修正 Info.plist 后执行 ad-hoc 签名。

构建过程会验证签名、运行 CLI 状态读取和打包后的界面点击自检。`--smoke` 额外启动 GUI，检查进程能持续运行。

ZIP 通过 `ditto` 生成，保留 `.app` 内的符号链接与签名文件，同时包含 README、使用说明、改编声明和配套文档。

测试范围包括路径展开、9 个客户端的安装/自检/还原、CLI、开关点击、顶部按钮与日志导出。所有写入测试使用临时夹具目录。

当前发布为 **arm64**，使用 ad-hoc 签名且未公证。Intel / universal2 需要相应架构的 Python / Tcl-Tk 环境重新构建。客户端升级后，配置位置和规则加载方式可能变化，应结合「全部检测」和客户端新会话核实。

## 源码目录

```text
src/main.py          程序入口
src/pojia_ui.py      当前 Canvas 界面
src/pojia_engine.py  路径、检测、安装、还原与 CLI
src/clients.json     客户端与目标文件配置
src/payloads/        改编自上游的规则、模板与知识资源
src/assets/logos/   界面使用的产品 PNG
src/wbp.py          可选 WorkBuddy 深度补丁模块，当前 GUI 无入口
src/uitest.py       打包后的界面点击自检
tests/              夹具回归、点击测试与版面检查
tools/logo-src/     图标输入资源与来源记录
assets/icon.icns    macOS 应用图标
build_mac.sh        .app / ZIP 构建脚本
setup_mac.sh        本地构建环境初始化
```

规则资源已随本改编版调整名称、激活词和群号；发布内容中的密钥样式值已替换为占位符。旧客户端配置项保留作参考，当前 GUI 只读取 `seats` 中的 9 项。
