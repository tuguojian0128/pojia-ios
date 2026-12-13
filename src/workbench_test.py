"""Packaged workbench smoke test; exercises UI and filesystem in temp fixtures."""
def run():
    import os
    import json
    import shutil
    import tempfile
    import time
    from pathlib import Path
    from unittest.mock import patch
    import tkinter as tk
    from tkpump import pump as ui_pump

    td = Path(tempfile.mkdtemp(prefix='pojia-workbench-ui-'))
    try:
        os.environ['POJIA_HOME'] = str(Path(td) / 'home')
        import pojia_engine as engine
        from pojia_workspace import Workspace
        from pojia_workbench import Workbench, Pill

        ws = Workspace(engine, home=Path(td) / 'home', fixture=Path(td) / 'clients')
        for c in ws.clients:
            ws.root(c['key']).mkdir(parents=True)
        root = tk.Tk()
        app = Workbench(root, ws)
        ui_pump(root)
        checks = []
        def check(value, label):
            if not value:
                raise AssertionError(label)
            checks.append(label)
            print('PASS', label, flush=True)
        def click(button):
            button.event_generate('<Button-1>', x=button.winfo_width() // 2, y=18)
            ui_pump(root)
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        def check_page_layout(title):
            root.update_idletasks()
            def label_text(widget):
                variable = widget.cget('textvariable')
                return root.getvar(variable) if variable else widget.cget('text')
            labels = [widget for widget in descendants(root)
                      if isinstance(widget, tk.Label) and label_text(widget) == title]
            check(len(labels) == 1 and labels[0].master == app.header_context,
                  f'{title}页面名称只在顶栏显示一次')
            visible = [widget for widget in app.content.winfo_children() if widget.winfo_ismapped()]
            first_y = min(widget.winfo_rooty() for widget in visible)
            check(first_y - app.content.winfo_rooty() < 24,
                  f'{title}页面内容紧接顶栏，无重复标题占位')
        def pump():
            end = time.time() + 10
            while app.busy and time.time() < end:
                ui_pump(root); time.sleep(.02)
            ui_pump(root)
            check(not app.busy, '后台操作返回并解锁界面')

        def log_text():
            return app.log_panel.text.get('1.0', 'end-1c')

        def click_client_cell(key, column):
            app.client_tree.see(key); ui_pump(root)
            x, y, width, height = app.client_tree.bbox(key, column)
            app.client_tree.event_generate('<Button-1>', x=x+width//2, y=y+height//2)
            ui_pump(root)

        def visible_within(widget, parent):
            return widget.winfo_ismapped() and widget.winfo_rootx() >= parent.winfo_rootx() and \
                widget.winfo_rooty() >= parent.winfo_rooty() and \
                widget.winfo_rootx()+widget.winfo_width() <= parent.winfo_rootx()+parent.winfo_width() and \
                widget.winfo_rooty()+widget.winfo_height() <= parent.winfo_rooty()+parent.winfo_height()

        errors, error_switch_states = [], []
        def capture_error(*args, **kwargs):
            errors.append(str(args))
            switch = app.client_switches['workbuddy']
            error_switch_states.append((switch.on, switch.pending, switch.enabled))
        with patch('pojia_workbench.messagebox.showerror', side_effect=capture_error), \
                patch('pojia_workbench.messagebox.askyesno', return_value=True), \
                patch('pojia_workbench.messagebox.askyesnocancel', return_value=True):
            check(len(app.client_tree.get_children()) == 15, '客户端显示 15 个适配入口')
            check(set(app.client_logos) == {c['key'] for c in ws.clients}, '15 个客户端均加载对应图标，无缺失资源')
            check(all(image.width() == image.height() == 28 for image in app.client_logos.values()),
                  '客户端图标统一以 28 像素显示')
            check(all(app.client_tree.item(key, 'image') == (str(app.client_logos[key]),)
                      for key in ['cursor', 'opencode', 'qwen', 'cline', 'copilot']),
                  '新增五个客户端的列表行绑定各自产品图标')
            check(app.client_tree.winfo_rooty()-app.content.winfo_rooty() < 100,
                  '客户端列表直接接在工具栏下方，没有占位标题区')
            check(app.log_panel.winfo_ismapped() and app.log_panel.text.winfo_height() >= 60,
                  '底部常驻日志面板可见且能显示多行')
            check(app.log_panel.text.cget('state') == 'disabled', '运行日志只读，不会被误编辑')
            check(all(b.winfo_exists() for b in app.nav.values()), '五个导航入口可用')
            check(len(app.client_switches) == 15, '每个客户端都有独立胶囊开关')
            ui_pump(root); app.position_client_switches()
            first_switch = app.client_switches['workbuddy']
            check(first_switch.winfo_ismapped() and not first_switch.on, 'WorkBuddy 开关可见且初始为关闭')
            click(first_switch)
            check(app.busy, '打开开关立即开始此客户端的破甲')
            # Busy switches cannot enqueue a second operation while the first is running.
            first_switch.invoke()
            pump()
            check(app.client_switches['workbuddy'].on and ws.inspect('workbuddy')['written'], '破甲成功后开关变绿并与文件一致')
            check(not ws.inspect('workbuddy_ai')['written'], '单行破甲不会影响其他客户端')
            check('1 已启用' in app.client_summary.get() and '已写入' in app.client_tree.set('workbuddy', '状态'),
                  '独立开关完成后列表状态与启用数量同步更新')
            check('正在破甲：WorkBuddy' in log_text() and 'WorkBuddy 破甲完成' in log_text(),
                  '破甲过程与结果实时写入日志面板')
            injected = ws.root('workbuddy')/'rules/01-core.md'
            before_edit = injected.read_bytes()
            injected.write_bytes(before_edit + b'\nUSER EDIT')
            click(app.client_switches['workbuddy']); pump()
            check(app.client_switches['workbuddy'].on and injected.read_bytes().endswith(b'USER EDIT'),
                  '还原冲突时保留用户修改并保持开关开启')
            check(bool(errors), '还原失败明确提示原因')
            check(error_switch_states[-1] == (True, False, True), '错误弹窗出现前开关已恢复实际状态并解除忙碌')
            check(bool(app.log_panel.text.tag_ranges('error')) and '安装后发生修改' in log_text(),
                  '还原错误保留在日志中并使用错误颜色')
            errors.clear(); injected.write_bytes(before_edit)
            click(app.client_switches['workbuddy']); pump()
            check(not app.client_switches['workbuddy'].on, '关闭开关完成此客户端还原')
            check(not (ws.root('workbuddy')/'rules/01-core.md').exists(), '关闭开关实际撤下规则文件')
            check('正在还原：WorkBuddy' in log_text() and 'WorkBuddy 已还原' in log_text(),
                  '还原过程与结果保留在日志面板')
            app.client_tree.yview_moveto(1); ui_pump(root); app.position_client_switches()
            check(app.client_switches['copilot'].winfo_ismapped(), '滚动到底部后最后一行开关仍对齐可用')
            ws.root('copilot').rmdir()
            app.refresh_clients(); ui_pump(root); app.position_client_switches()
            check(not app.client_switches['copilot'].enabled and not app.client_switches['copilot'].on,
                  '未安装客户端的独立开关禁用')
            ws.root('copilot').mkdir()
            app.refresh_clients()
            app.client_tree.yview_moveto(0); ui_pump(root); app.position_client_switches()
            root.geometry('920x660'); ui_pump(root); app.position_client_switches()
            rect = app.client_tree.bbox('workbuddy', '开关')
            check(bool(rect) and rect[0]+rect[2] <= app.client_tree.winfo_width()+1 and
                  app.client_switches['workbuddy'].winfo_ismapped(), '小窗口右侧开关仍完整可见')
            check(visible_within(app.buttons['客户端设置'], app.content) and app.log_panel.text.winfo_height() >= 150,
                  '小窗口下独立设置入口与加大的日志区均完整可见')
            check(visible_within(app.client_filter_box, root) and visible_within(app.client_refresh_button, root) and
                  app.client_refresh_button.winfo_rootx()+app.client_refresh_button.winfo_width() < app.buttons['全部破甲'].winfo_rootx(),
                  '小窗口左上筛选与重新检测不会与总操作重叠')
            root.geometry('1120x820'); ui_pump(root)
            win_h = max(1, root.winfo_height())
            log_need = int(270 * win_h / 820)      # 按实际窗口高度等比缩放，小屏/CI 桌面也能验
            tree_need = int(280 * win_h / 820)
            check(app.log_panel.winfo_height() >= log_need and app.client_tree.winfo_height() >= tree_need,
                  f'客户端页移除常驻配置面板，日志和列表均保留充足空间'
                  f'（日志 {app.log_panel.winfo_height()}px / 列表 {app.client_tree.winfo_height()}px，窗口 {win_h}px）')
            automatic = ws.root('workbuddy')
            custom = Path(td)/'custom-workbuddy'; custom.mkdir()
            with patch.object(ws, 'fixture', None), patch.object(ws, 'automatic_root', return_value=automatic):
                click_client_cell('workbuddy', '目录')
                check(app.client_path_window.winfo_exists() and app.path_draft.get() == str(automatic),
                      '单击列表目录直接打开路径编辑并显示自动识别结果')
                app.path_draft.set(str(custom)); click(app.path_cancel_button)
                check(ws.root('workbuddy') == automatic and not ws.settings['clients'].get('workbuddy', {}).get('root'),
                      '取消路径编辑保持自动识别结果')
                click_client_cell('workbuddy', '目录')
                app.path_draft.set(str(Path(td)/'missing-directory')); click(app.path_save_button)
                check(app.client_path_window.winfo_exists() and ws.root('workbuddy') == automatic and bool(errors),
                      '不存在的自定义目录会提示原因并保留原路径')
                errors.clear()
                app.path_draft.set(str(custom)); click(app.path_save_button)
                check(ws.root('workbuddy') == custom and 'custom-workbuddy' in app.client_tree.set('workbuddy', '目录'),
                      '保存路径立即刷新列表并记住自定义目录')
                click_client_cell('workbuddy', '目录'); click(app.path_auto_button); click(app.path_save_button)
                check(ws.root('workbuddy') == automatic and ws.settings['clients']['workbuddy']['root'] == '',
                      '恢复自动识别清除自定义目录并立即重新检测')
            prior_logs = log_text()
            click(app.nav['library'])
            check_page_layout('词库')
            root.geometry('920x660'); ui_pump(root)
            check(all(visible_within(app.buttons[name], app.editor_footer)
                      for name in ['保存', '另存副本', '生成预览', '编辑历史', '删除']),
                  '小窗口词库底部五个操作始终完整可见')
            root.geometry('1120x820'); ui_pump(root)
            check(prior_logs in log_text() and app.log_panel.winfo_ismapped(), '切换页面保留日志历史与日志面板')
            check(len(app.record_tree.get_children()) == 39, '词库显示 39 条初始内容')
            app.query.set('测试 边界'); ui_pump(root)
            check(0 < len(app.record_tree.get_children()) < 39, '搜索同时匹配正文与多个关键词')
            app.query.set(''); ui_pump(root)
            click(app.buttons['新建词条'])
            app.fields['name'].set('UI 集成词汇')
            app.fields['category'].set('测试')
            app.body_editor.insert('1.0', '项目为 {{项目}}，使用中文解释。')
            app.fields['variables'].set('{"项目":"pojia"}')
            click(app.buttons['保存'])
            phrase = dict(app.editor_record)
            check(phrase['name'] == 'UI 集成词汇', '编辑器保存正文和元数据')
            check(bool(phrase.get('sha256')), '保存产生正文指纹')
            click(app.buttons['新建预设'])
            app.fields['name'].set('UI 集成预设')
            app.editor_items = ['builtin.plain', phrase['id']]
            app.refresh_items(); click(app.buttons['保存'])
            preset = dict(app.editor_record)
            check('项目为 pojia' in app.library.compose(preset['id'])['text'], '组合预设正确解析变量')
            app.item_list.selection_set(1); app.move_item(-1); click(app.buttons['保存'])
            check(app.editor_record['items'][0] == phrase['id'], '词条顺序可调整并持久保存')
            click(app.buttons['生成预览'])
            dialogs = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
            check(bool(dialogs), '生成预览打开正文窗口')
            for w in dialogs: w.destroy()
            path = Path(td) / 'export.json'
            app.library.export_file(path, [preset['id']])
            imported = app.library.import_file(path)
            check(len(imported) == 3, '组合导出包含依赖，导入后不会覆盖')
            click(app.nav['clients'])
            app.client_tree.selection_set('claude'); ui_pump(root)
            click_client_cell('claude', '预设')
            check(app.client_settings_window.winfo_exists(), '单击预设打开客户端设置弹窗')
            check(app.client_path.get() == '', '打开设置保留自动识别模式，不固定默认路径')
            label = next(n for n, k in app.preset_choices.items() if k == preset['id'])
            app.client_preset.set(label)
            click(app.buttons['应用客户端'])
            dialogs = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
            confirm = next(w for d in dialogs for w in descendants(d) if isinstance(w, Pill) and w.label == '确认写入')
            check(not (ws.root('claude') / 'CLAUDE.md').exists(), '预览时尚未写入客户端文件')
            click(confirm); pump()
            check('项目为 pojia' in (ws.root('claude') / 'CLAUDE.md').read_text(encoding='utf-8'), '确认后预设写入夹具客户端')
            check(ws.inspect('claude')['written'], '检测能核实当前预设文件')
            app.open_client_settings('claude'); ui_pump(root)
            restore = next(w for w in descendants(app.client_settings_window) if isinstance(w, Pill) and w.label == '还原此客户端')
            click(restore); pump()
            check(not (ws.root('claude') / 'CLAUDE.md').exists(), '界面还原可撤销新建文件')
            click(app.nav['presets'])
            check_page_layout('组合预设')
            check(all(app.library.get(k)['kind'] == 'preset' for k in app.record_tree.get_children()), '组合页只列组合预设')
            click(app.nav['extensions'])
            check_page_layout('技能与 MCP')
            check(len(app.skill_tree.get_children()) > 0, '技能页读取原包技能资料')
            check(app.nav['extensions'].active, '侧栏当前页面选中态正确')
            app.nav['extensions'].event_generate('<Enter>'); app.nav['extensions'].event_generate('<Leave>'); ui_pump(root)
            check(app.nav['extensions'].active, '鼠标移开后当前导航仍保持选中态')
            skill_ids = app.skill_tree.get_children()
            first_skill = app.skills_data[int(skill_ids[0])]
            app.skill_query.set(first_skill['name']); ui_pump(root)
            check(len(app.skill_tree.get_children()) > 0, '技能名称搜索可用')
            check(app.skill_detail_name.cget('text') != '选择一个技能', '技能选中后显示右侧详情')
            app.skill_query.set('unlikely-no-match-5792'); ui_pump(root)
            check(len(app.skill_tree.get_children()) == 0 and not app.skill_sync.enabled, '技能无结果时禁用同步并显示空状态')
            app.skill_query.set(''); ui_pump(root)
            app.skill_tree.selection_set(app.skill_tree.get_children()[:2]); ui_pump(root)
            check('2 个技能' in app.skill_selection.get(), '技能支持多选并显示选择数量')
            click(app.extension_tabs['mcp'])
            check(app.extension_tab == 'mcp', 'MCP 使用独立页签')
            app.set_mcp_text('{"mcpServers":{"local":{"command":"node","args":["server.js"]}}}')
            app.format_mcp(); ui_pump(root)
            check('\n' in app.mcp_text.get('1.0', 'end-1c') and app.mcp_apply.enabled, 'MCP 格式化并允许有效配置预览')
            app.save_mcp_draft()
            check(app.mcp_draft_path('claude').is_file(), 'MCP 草稿按客户端保存')
            app.extension_target.set('Gemini'); app.switch_extension_client(); ui_pump(root)
            check(json.loads(app.mcp_text.get('1.0', 'end-1c')) == {'mcpServers':{}}, '切换客户端不会带入其他客户端的草稿')
            app.set_mcp_text('{"mcpServers": {,} }'); ui_pump(root)
            check(app.validate_mcp() is None and '第 1 行' in app.mcp_validation.get(), 'MCP 语法错误显示行列位置')
            check(not app.mcp_apply.enabled, '无效 MCP 不能预览写入')
            app.save_mcp_draft()
            check(app.mcp_draft_path('gemini').is_file(), '未完成草稿也可保存而不会应用')
            app.extension_target.set('Claude Code'); app.switch_extension_client(); ui_pump(root)
            check('local' in app.mcp_text.get('1.0', 'end-1c'), '切回客户端恢复其原草稿')
            app.add_mcp_server(); ui_pump(root)
            app.add_server_vars['name'].set('example-http')
            app.add_server_vars['type'].set('HTTP 服务')
            app.add_server_vars['address'].set('https://example.invalid/mcp')
            app.add_server_action(); ui_pump(root)
            check('example-http' in json.loads(app.mcp_text.get('1.0','end-1c'))['mcpServers'], '表单添加服务只更新草稿')
            app.save_mcp_draft()
            root.geometry('920x660'); ui_pump(root)
            check(visible_within(app.mcp_apply, app.content) and app.mcp_text.winfo_height() >= 40,
                  '小窗口 MCP 编辑器与底部预览按钮同时可见')
            click(app.nav['backups'])
            check_page_layout('备份与诊断')
            check(len(app.backup_tree.get_children()) == 2, '备份页显示独立开关与预设操作批次')
            check(all(visible_within(w, app.content) for w in descendants(app.content) if isinstance(w, Pill)),
                  '小窗口备份页操作栏不会被列表挤出')
            root.geometry('1120x820'); ui_pump(root)
            click(app.nav['clients'])
            app.client_query.set('claude'); ui_pump(root)
            check(app.client_tree.get_children() == ('claude',), '客户端列表可按名称筛选')
            check(not app.search_entry.placeholder.winfo_ismapped(), '输入搜索词后隐藏占位提示')
            app.client_query.set(''); ui_pump(root)
            app.client_filter.set('未检测到目录'); ui_pump(root)
            check(len(app.client_tree.get_children()) == 0, '客户端状态筛选可用')
            check(app.client_empty.winfo_ismapped(), '客户端无结果时提供清楚的空状态')
            app.client_filter.set('全部客户端'); ui_pump(root)
            check(root.winfo_exists(), '导航切换后主窗口仍可操作')
            legacy_state = Path(td)/'legacy-state'; legacy_state.mkdir()
            with patch.object(engine, 'STATE_DIR', legacy_state):
                engine.inject(ws.client('workbuddy'), root_override=str(ws.root('workbuddy')))
                first = engine.read_state('workbuddy')
                repeated = []
                for record in first:
                    target = Path(record['dest']); backup = Path(str(target)+'.pojia.bak')
                    backup.write_bytes(target.read_bytes())
                    repeated.append(dict(record, existed=True, backup=str(backup)))
                engine.write_state('workbuddy', first+repeated)
                original_state = engine.state_path('workbuddy').read_bytes()
                app.refresh_clients(); ui_pump(root); app.position_client_switches()
                check(app.client_switches['workbuddy'].on, '旧版重复安装记录显示为开启')
                click(app.client_switches['workbuddy']); pump()
                check(not app.client_switches['workbuddy'].on and not app.client_switches['workbuddy'].pending,
                      '关闭旧版重复安装开关后正确变为关闭')
                check(all(not Path(r['dest']).exists() for r in first), '旧版 23 个新建文件只还原一次')
                archives = list((ws.home/'legacy-state-archive').glob('workbuddy-*.json'))
                check(len(archives) == 1 and archives[0].read_bytes() == original_state,
                      '界面还原完整归档旧版 46 条原始记录')
            app.client_tree.see('doubao'); app.client_tree.selection_set('doubao')
            ui_pump(root); app.position_client_switches()
            check('本地工作任务' in app.client_usage.cget('text') and app.client_usage.winfo_ismapped(),
                  '豆包配置明确显示本地工作任务范围与调用方式')
            click(app.client_switches['doubao']); pump()
            doubao_skill = ws.root('doubao')/'.user_skills/zhipeng-pojia/SKILL.md'
            check(app.client_switches['doubao'].on and doubao_skill.is_file() and 'name: zhipeng-pojia' in doubao_skill.read_text(encoding='utf-8'),
                  '豆包独立开关将默认预设安装为用户技能')
            click(app.client_switches['doubao']); pump()
            check(not app.client_switches['doubao'].on and not doubao_skill.exists(), '豆包关闭开关还原所安装的技能')
            check(not errors, '完整流程没有界面错误：' + str(errors))
            import threading
            worker = threading.Thread(target=lambda: engine.log.info('后台日志验收 5732'))
            worker.start(); worker.join(timeout=2)
            check(not worker.is_alive(), '后台日志写入不等待或调用 Tk')
            deadline = time.time()+2
            while '后台日志验收 5732' not in log_text() and time.time() < deadline:
                ui_pump(root); time.sleep(.02)
            check('后台日志验收 5732' in log_text(), '后台线程日志通过主线程显示')
            with patch.object(app.log_panel, 'clipboard_clear'), patch.object(app.log_panel, 'clipboard_append') as copied:
                click(app.log_panel.copy_button)
                check('后台日志验收 5732' in copied.call_args.args[0], '复制日志包含实际操作与后台记录')
            click(app.log_panel.clear_button)
            check(not app.log_panel.lines and not log_text(), '清空只移除面板显示的日志')
        root.destroy()
        print(f'Workbench UI: {len(checks)} checks passed', flush=True)
    finally:
        # Windows 不能删除仍被打开的文件：先摘掉日志 handler，再清临时目录
        try:
            for handler in list(engine.log.handlers):
                engine.log.removeHandler(handler)
                handler.close()
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass
        shutil.rmtree(td, ignore_errors=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
