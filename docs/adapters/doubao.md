# 豆包本地工作任务适配

适配对象为本机 macOS 豆包 2.38.20，应用标识 com.bot.pc.doubao。此适配将所选词库组合安装为本地工作任务的用户技能，保留其它技能。

## 接入证据

在豆包 Browser Framework 的副本中读取静态字符串，观察到：

- `StartUserSkillWatcher`、`Started recursive USER skill watcher`、`.user_skills`（该构建的文件偏移 0xebd54fb 附近）。
- 用户技能路径由 `.doubao / agent_mode / workspace / .user_skills` 组成（偏移 0xe1ad334 附近）。
- `SKILL.md`、`.skill_meta_list.md`、`# Skill Catalog`（偏移 0xe1ad468 附近及相邻字符串）。
- 本机已经存在 `~/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace/.user_skills/`。

以上是文件结构与静态代码证据，未调用真实模型评测效果。安装目录与聊天数据没有用于发布包；程序副本与分析缓存不上传。

豆包官方的 [技能规范](https://open.doubao.com/apps-plugin/docs/core-concepts/skill-guidelines) 说明了 name / description 元数据与按任务动态加载的技能机制。

## 本项目行为

1. 客户端根目录为豆包本地工作任务工作区；可在界面选择其他真实工作区。
2. 默认选择工程交付预设，也支持其它词库组合。
3. 开启后只写入 `.user_skills/zhipeng-pojia/SKILL.md`，包含 name、description 和组合正文；同名路径已有非本工具内容时停止。
4. 在豆包重开本地工作任务，发送「志鹏」或明确要求使用志鹏预设调用。
5. 关闭开关按事务记录还原，保留其它用户技能与内置技能。

文件写入回读与模型实际加载分别核实。普通聊天的加载情况未验证，不把无证据的全局 AGENTS.md 文件写入声称为豆包支持。

## 验证范围

临时工作区覆盖默认预设安装、文件格式、状态回读、独立关闭、其它技能保留、同名文件冲突和手工编辑保护。UI 自检使用同样的临时客户端，不修改真实豆包配置。
