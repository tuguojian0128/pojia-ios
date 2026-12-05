# 产品图标来源

2026-12-05 更新。此目录保留输入资源；界面使用 `src/assets/logos/` 中的 56px PNG，运行时显示为 28px。只裁去透明边距、等比缩放，保留原图颜色和形状；Copilot 使用适合深色背景的白色前景。

| 席位 | 输入资源 | 来源 |
|---|---|---|
| WorkBuddy / WorkBuddy AI | workbuddy.png | 本机 `/Applications/WorkBuddy.app/Contents/Resources/icon.icns` |
| DeepSeek Harness | deepseek.png | 本机 `/Applications/DeepSeek Harness.app/Contents/Resources/icon.icns` |
| Codex | codex.png | 本机 `/Applications/ChatGPT.app/Contents/Resources/icon-codex-dark-color.png`，应用标识 `com.openai.codex` |
| Claude Code | claude.png | 本机 `/Applications/Claude.app/Contents/Resources/electron.icns` |
| Gemini | gemini.png | 本机 `/Applications/Gemini.app/Contents/Resources/AppIcon.icns` |
| Grok | grok.svg | 原仓库 `tools/logo-src/grok.svg` 的 Grok 产品标识，来源为 Iconify 图标集；替换原先的 xAI 公司标识 |
| Antigravity | antigravity.png | [Google 官方素材页](https://antigravity.google/press)，[彩色图标 PNG](https://antigravity.google/assets/image/brand/antigravity-icon__full-color.png) |
| GLM / ZCode | zcode.png | [ZCode 官网](https://zcode.z.ai/en)，[192px 网站图标](https://zcode.z.ai/favicon-192x192.png?v=20260707-transparent) |
| Cursor | cursor.png | [Cursor 官方品牌页](https://cursor.com/brand)，[官方 192px 应用图标](https://cursor.com/marketing-static/icon-192x192-light.png) |
| OpenCode | opencode.png | [官方仓库正式版应用图标](https://github.com/anomalyco/opencode/blob/2909c664d613ac96376d6712e7ecae053e96129e/packages/desktop/icons/prod/128x128.png) |
| Qwen Code | qwen.png | [QwenLM 官方仓库应用图标](https://github.com/QwenLM/qwen-code/blob/cc8f3330a4188a8a2772c213ca1272e3667e8503/packages/desktop/src-tauri/icons/128x128.png) |
| Cline | cline.png | [Cline 官方仓库品牌图标](https://github.com/cline/cline/blob/fa6a3452b84b64cf6b04c59aebdb42f1386c540a/assets/branding/cline-app-icon.png) |
| Copilot CLI | copilot.svg | [GitHub 官方 Octicons Copilot 图标](https://github.com/primer/octicons/blob/3373ca66d742139a82ba6cac8e25bde287b79c15/icons/copilot-24.svg)，[MIT 许可](LICENSE-octicons.txt) |
| 豆包 | doubao.png | 本机豆包 2.38.20 `/Applications/Doubao.app/Contents/Resources/app.icns`，标识 `com.bot.pc.doubao` |

WorkBuddy 的两个席位共用同一产品图标。图标随应用打包，运行时无需下载。

新增五个图标可在 macOS 运行 `python tools/prepare_client_logos.py` 从上述本地输入资源重新生成，无需下载或第三方图像库。
