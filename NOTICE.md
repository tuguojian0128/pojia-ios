# 改编与来源声明

## 原项目

**志鹏破甲器 macOS 版 v1.0.2 改编并移植自海水破甲器 Windows EXE 版。**

- 原项目：[550550123/pojia-public](https://github.com/550550123/pojia-public)
- 原始发布形态：`海水破甲器.exe` / Windows 分发包
- 本改编版：[tuguojian0128/pojia-ios](https://github.com/tuguojian0128/pojia-ios)

本项目沿用并适配了原版程序逻辑、客户端规则、模板、技能与知识资源。上述原始内容的作者与权利归原项目作者及相应权利人。

本改编版主要增加 macOS 路径与数据目录适配、`.app` 打包、界面交互修正、胶囊按钮与开关、产品图标，以及「志鹏破甲器」名称、1.0.2 版本号、激活词「志鹏」和群号 976449312。

原项目未提供明确的开源许可证，本仓库未替上游另行指定许可证；本声明用于说明来源和修改关系。

## 产品图标

界面中的 WorkBuddy、DeepSeek、Codex、Claude、Grok、Gemini、Antigravity、ZCode、Cursor、OpenCode、Qwen Code、Cline、GitHub Copilot、豆包图标属于各自产品及权利人，仅用于标识所对应的客户端。图标的逐项输入资源与来源记录见 [产品图标来源](tools/logo-src/official/README.md)。GitHub Copilot 使用 GitHub 官方 Octicons 图标，原许可见同目录 LICENSE-octicons.txt。

本项目与图标所指产品之间的适配关系，不表示获得这些产品的官方背书。

## 词库工作台新增内容

2026-12-05 新增的 pojia_library.py、pojia_workspace.py、pojia_workbench.py、pojia_widgets.py、pojia_extensions.py、pojia_log.py、workbench_test.py 与 library_seed.json 中的原创词库采用 MIT 许可，见 LICENSE-workbench.txt。此许可仅覆盖上述新增内容及相应新增测试，不改变原包资源的来源与许可。

参考 YS-pojia-Source、pojia-modifier、DSH-Preset-Plus、CC Switch 和 rulesync 的公开功能设计，本次由本项目独立实现统一工作台；未直接打包其代码、提示词资料集或自动评测框架。
