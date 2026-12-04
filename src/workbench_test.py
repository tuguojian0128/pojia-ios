"""Packaged workbench smoke test; exercises UI and filesystem in temp fixtures."""
def run():
    import os
    import json
    import tempfile
    import time
    from pathlib import Path
    from unittest.mock import patch
    import tkinter as tk

    with tempfile.TemporaryDirectory(prefix='pojia-workbench-ui-') as td:
        os.environ['POJIA_HOME'] = str(Path(td) / 'home')
        import pojia_engine as engine
        from pojia_workspace import Workspace
        from pojia_workbench import Workbench, Pill

        ws = Workspace(engine, home=Path(td) / 'home', fixture=Path(td) / 'clients')
        for c in ws.clients:
            ws.root(c['key']).mkdir(parents=True)
        root = tk.Tk()
        app = Workbench(root, ws)
        root.update()
        checks = []
        def check(value, label):
            if not value:
                raise AssertionError(label)
            checks.append(label)
            print('PASS', label, flush=True)
        def click(button):
            button.event_generate('<Button-1>', x=button.winfo_width() // 2, y=18)
            root.update()
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        def pump():
            end = time.time() + 10
            while app.busy and time.time() < end:
                root.update(); time.sleep(.02)
            root.update()
            check(not app.busy, '后台操作返回并解锁界面')

        errors = []
        with patch('pojia_workbench.messagebox.showerror', side_effect=lambda *a, **k: errors.append(str(a))), \
                patch('pojia_workbench.messagebox.askyesno', return_value=True), \
                patch('pojia_workbench.messagebox.askyesnocancel', return_value=True):
            check(len(app.client_tree.get_children()) == 14, '客户端显示 14 个适配入口')
            check(all(b.winfo_exists() for b in app.nav.values()), '五个导航入口可用')
            click(app.nav['library'])
            check(len(app.record_tree.get_children()) == 39, '词库显示 39 条初始内容')
            app.query.set('测试 边界'); root.update()
            check(0 < len(app.record_tree.get_children()) < 39, '搜索同时匹配正文与多个关键词')
            app.query.set(''); root.update()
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
            app.client_tree.selection_set('claude'); root.update()
            label = next(n for n, k in app.preset_choices.items() if k == preset['id'])
            app.client_preset.set(label)
            click(app.buttons['应用客户端'])
            dialogs = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
            confirm = next(w for d in dialogs for w in descendants(d) if isinstance(w, Pill) and w.label == '确认写入')
            check(not (ws.root('claude') / 'CLAUDE.md').exists(), '预览时尚未写入客户端文件')
            click(confirm); pump()
            check('项目为 pojia' in (ws.root('claude') / 'CLAUDE.md').read_text(), '确认后预设写入夹具客户端')
            check(ws.inspect('claude')['written'], '检测能核实当前预设文件')
            restore = next(w for w in descendants(app.content) if isinstance(w, Pill) and w.label == '还原此客户端')
            click(restore); pump()
            check(not (ws.root('claude') / 'CLAUDE.md').exists(), '界面还原可撤销新建文件')
            click(app.nav['presets'])
            check(all(app.library.get(k)['kind'] == 'preset' for k in app.record_tree.get_children()), '组合页只列组合预设')
            click(app.nav['extensions'])
            check(len(app.skill_tree.get_children()) > 0, '技能页读取原包技能资料')
            click(app.nav['backups'])
            check(len(app.backup_tree.get_children()) == 1, '备份页显示本次操作批次')
            click(app.nav['clients'])
            check(root.winfo_exists(), '导航切换后主窗口仍可操作')
            check(not errors, '完整流程没有界面错误：' + str(errors))
        root.destroy()
        print(f'Workbench UI: {len(checks)} checks passed', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
