"""Skills browser and per-client MCP editor for the native workbench."""
from __future__ import annotations

import json
import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from pojia_ui import FONT_UI
from pojia_widgets import BG, CARD, FIELD, FG, MUT, BLUE, GREEN, AMBER, BORDER, SearchField, short_path
from pojia_workspace import SKILL_DIRS, MCP_FILES, redacted, atomic


def parse_servers(text, allow_empty=True):
    def pairs(items):
        obj = {}
        for key, value in items:
            if key in obj:
                raise ValueError('存在重复字段：' + key)
            obj[key] = value
        return obj
    obj = json.loads(text, object_pairs_hook=pairs)
    if not isinstance(obj, dict) or not isinstance(obj.get('mcpServers'), dict):
        raise ValueError('最外层需要包含 mcpServers 对象')
    if not allow_empty and not obj['mcpServers']:
        raise ValueError('请先添加一个 MCP 服务')
    for name, server in obj['mcpServers'].items():
        if not name.strip() or not isinstance(server, dict):
            raise ValueError('每个服务需要名称和配置对象')
        if 'args' in server and (not isinstance(server['args'], list) or
                                 not all(isinstance(v, str) for v in server['args'])):
            raise ValueError(name + '：args 应为字符串数组')
    return obj


class ExtensionsPage:
    def extensions_page(self):
        self.heading('技能与 MCP', '把技能和工具连接整理到一起，按客户端独立配置。')
        tabs = self.row(self.content)
        self.extension_tabs = {}
        for key, label in [('skills', '技能库'), ('mcp', 'MCP 配置')]:
            b = self.button(tabs, label, lambda k=key: self.switch_extension_tab(k), width=112)
            b.set_active(key == self.extension_tab)
            self.extension_tabs[key] = b
        targets = SKILL_DIRS if self.extension_tab == 'skills' else MCP_FILES
        self.extension_names = {c['name']: c['key'] for c in self.ws.clients if c['key'] in targets}
        if self.extension_key not in targets:
            self.extension_key = 'claude'
        selected = self.ws.client(self.extension_key)['name']
        toolbar = tk.Frame(tabs, bg=BG)
        toolbar.pack(side='right')
        self.label(toolbar, '同步到' if self.extension_tab == 'skills' else '配置客户端', 9, True).pack(side='left', padx=(0, 10))
        self.extension_target = tk.StringVar(value=selected)
        choice = ttk.Combobox(toolbar, textvariable=self.extension_target, values=list(self.extension_names),
                              state='readonly', width=18)
        choice.pack(side='left')
        choice.bind('<<ComboboxSelected>>', self.switch_extension_client)
        self.extension_location = tk.StringVar(value='')
        tk.Label(self.content, textvariable=self.extension_location, font=(FONT_UI, 9), bg=BG, fg=MUT,
                 anchor='w').pack(fill='x', pady=(2, 8))
        self.update_extension_location()
        if self.extension_tab == 'skills':
            self.skills_page()
        else:
            self.mcp_page()

    def extension_client(self):
        value = self.extension_target.get()
        return self.extension_names.get(value, value)

    def switch_extension_tab(self, tab):
        if tab == self.extension_tab or not self.guard():
            return
        self.extension_key = self.extension_client()
        self.extension_tab = tab
        self.show('extensions')

    def switch_extension_client(self, _=None):
        key = self.extension_client()
        if self.mcp_dirty and not self.guard():
            self.extension_target.set(self.ws.client(self.extension_key)['name'])
            return
        self.extension_key = key
        self.update_extension_location()
        if self.extension_tab == 'skills':
            self.refresh_skills()
        else:
            self.load_mcp_draft()

    def update_extension_location(self):
        key = self.extension_client()
        path = self.ws.root(key)
        self.extension_location.set(short_path(path) + ('  ·  目录已找到' if path.is_dir() else '  ·  需先配置目录'))

    def skills_page(self):
        toolbar = self.row(self.content)
        self.skill_query = tk.StringVar()
        self.skill_source = tk.StringVar(value='全部来源')
        self.search_entry = SearchField(toolbar, self.skill_query, '搜索技能名称或说明…', width=22)
        self.search_entry.pack(side='left', fill='x', expand=True, padx=(0, 10))
        ttk.Combobox(toolbar, textvariable=self.skill_source, values=['全部来源', '原包资料', '我的技能'],
                     state='readonly', width=11).pack(side='left', padx=(0, 10))
        self.button(toolbar, '导入技能', self.import_skill, width=100)
        self.skills_data = self.ws.skills()
        self.skill_count = tk.StringVar()
        tk.Label(self.content, textvariable=self.skill_count, bg=BG, fg=MUT, anchor='w',
                 font=(FONT_UI, 9)).pack(fill='x', pady=(5, 10))
        split = tk.PanedWindow(self.content, orient='horizontal', bg=BG, sashwidth=12, bd=0)
        split.pack(fill='both', expand=True)
        left = tk.Frame(split, bg=BG)
        right = tk.Frame(split, bg=CARD, padx=16, pady=12, highlightthickness=1, highlightbackground=BORDER)
        split.add(left, minsize=235, width=310); split.add(right, minsize=275)
        self.skill_tree = self.tree(left, ('技能', '来源'), (230, 105), height=6)
        self.skill_tree.configure(selectmode='extended')
        self.skill_tree.bind('<<TreeviewSelect>>', self.select_skill)
        self.skill_tree.bind('<Double-1>', lambda _: self.view_skill())
        self.skill_detail_name = self.label(right, '选择一个技能', 14)
        self.skill_detail_name.pack(anchor='w', pady=(0, 6))
        self.skill_detail_meta = self.label(right, '在左侧选择，查看说明与同步状态。', 9, True)
        self.skill_detail_meta.pack(fill='x', pady=(0, 8))
        self.skill_detail_path = self.label(right, '', 9, True)
        self.skill_detail_path.pack(fill='x', pady=(0, 10))
        self.skill_detail_path.bind('<Configure>', lambda e: self.skill_detail_path.configure(wraplength=max(180, e.width)))
        self.skill_detail_text = self.text(right, height=8, readonly=True)
        controls = self.row(right)
        controls.pack_configure(side='bottom', before=self.skill_detail_text.master)
        self.button(controls, '查看全文', self.view_skill, width=90)
        self.button(controls, '复制路径', self.copy_skill_path, width=90)
        bottom = self.row(self.content)
        bottom.pack_configure(side='bottom', before=split)
        self.skill_selection = tk.StringVar(value='按 ⌘ / Ctrl 或 Shift 可选择多个技能')
        tk.Label(bottom, textvariable=self.skill_selection, bg=BG, fg=MUT, font=(FONT_UI, 9)).pack(side='left')
        self.skill_sync = self.button(bottom, '预览同步', self.sync_skill, True, width=118)
        self.skill_sync.pack_configure(side='right', padx=0)
        self.skill_query.trace_add('write', lambda *_: self.refresh_skills())
        self.skill_source.trace_add('write', lambda *_: self.refresh_skills())
        self.refresh_skills()

    def refresh_skills(self):
        selected = self.skill_tree.selection()
        self.skill_tree.delete(*self.skill_tree.get_children())
        words = self.skill_query.get().casefold().split()
        count = 0
        for i, skill in enumerate(self.skills_data):
            source = self.skill_source.get()
            if source != '全部来源' and skill['source'] != source:
                continue
            haystack = ' '.join((skill['name'], skill['source'], skill['body'])).casefold()
            if not all(word in haystack for word in words):
                continue
            self.skill_tree.insert('', 'end', iid=str(i), values=(skill['name'], skill['source']),
                                   tags=('odd' if count % 2 else 'even',))
            count += 1
        self.skill_count.set(f'{count} 个技能' + (' · 搜索结果' if words else ' · 双击查看完整内容'))
        keep = [k for k in selected if self.skill_tree.exists(k)]
        if not keep and self.skill_tree.get_children():
            keep = [self.skill_tree.get_children()[0]]
        if keep:
            self.skill_tree.selection_set(keep)
        self.select_skill()

    def selected_skills(self):
        return [self.skills_data[int(k)] for k in self.skill_tree.selection()]

    def select_skill(self, _=None):
        selected = self.selected_skills()
        self.skill_sync.set_enabled(bool(selected))
        if not selected:
            self.skill_detail_name.configure(text='没有匹配的技能')
            self.skill_detail_meta.configure(text='试试其他关键词或切换来源筛选。')
            self.skill_detail_path.configure(text='')
            self.skill_detail_text.configure(state='normal'); self.skill_detail_text.delete('1.0', 'end')
            self.skill_detail_text.configure(state='disabled')
            self.skill_selection.set('未选择技能')
            return
        skill = selected[0]
        self.skill_selection.set(f'已选 {len(selected)} 个技能 · 将同步到 {self.ws.client(self.extension_client())["name"]}')
        self.skill_detail_name.configure(text=skill['name'])
        state = '目标目录未找到'
        if self.ws.root(self.extension_client()).is_dir():
            try:
                plan = self.ws.skill_plan(self.extension_client(), skill)
                state = '已同步' if plan and all(c['before'] == c['after'] for c in plan) else '待更新' if any(c['before'] for c in plan) else '尚未同步'
            except ValueError as ex:
                state = str(ex)
        self.skill_detail_meta.configure(text=skill['source'] + '   ·   ' + state,
                                         fg=GREEN if state == '已同步' else MUT)
        self.skill_detail_path.configure(text=short_path(skill['path']))
        body = re.sub(r'\A---\s*\n.*?\n---\s*\n?', '', skill['body'], flags=re.S).strip()
        self.skill_detail_text.configure(state='normal')
        self.skill_detail_text.delete('1.0', 'end'); self.skill_detail_text.insert('1.0', body or skill['body'])
        self.skill_detail_text.configure(state='disabled')

    def view_skill(self):
        selected = self.selected_skills()
        if selected:
            skill = selected[0]
            self.dialog(skill['name'], skill['source'] + '\n' + skill['path'] + '\n\n' + skill['body'])

    def copy_skill_path(self):
        if self.selected_skills():
            self.copy(self.selected_skills()[0]['path'])

    def import_skill(self):
        path = filedialog.askdirectory(parent=self.root, title='选择包含 SKILL.md 的目录')
        if path:
            try:
                dest = self.ws.import_skill(path)
                self.skills_data = self.ws.skills(); self.skill_query.set(''); self.skill_source.set('我的技能')
                self.refresh_skills()
                for i, skill in enumerate(self.skills_data):
                    if Path(skill['path']) == dest:
                        self.skill_tree.selection_set(str(i)); self.skill_tree.see(str(i))
                self.status_var.set('技能已导入，可在右侧检查内容后预览同步。')
            except Exception as ex:
                self.error(ex)

    def sync_skill(self):
        try:
            selected = self.selected_skills()
            if not selected:
                raise ValueError('先选择一个或多个技能')
            key = self.extension_client()
            if not self.ws.root(key).is_dir():
                raise ValueError('请先在客户端页配置 ' + self.ws.client(key)['name'] + ' 的目录')
            changes = [c for skill in selected for c in self.ws.skill_plan(key, skill)]
            self.confirm_changes(changes, f'同步 {len(selected)} 个技能到 {self.ws.client(key)["name"]}', 'skill')
        except Exception as ex:
            self.error(ex)

    def mcp_page(self):
        summary = tk.Frame(self.content, bg=CARD, padx=14, pady=7, highlightthickness=1, highlightbackground=BORDER)
        summary.pack(fill='x', pady=(4, 6))
        self.mcp_summary = tk.StringVar(value='尚未添加服务')
        tk.Label(summary, textvariable=self.mcp_summary, bg=CARD, fg=FG, font=(FONT_UI, 11), anchor='w').pack(fill='x')
        self.label(summary, '已有配置字段会保留；同名服务以预览中的内容替换。', 9, True).pack(anchor='w', pady=(5, 0))
        toolbar = self.row(self.content)
        self.label(toolbar, '服务配置', 12).pack(side='left')
        actions = tk.Frame(toolbar, bg=BG); actions.pack(side='right')
        self.button(actions, '添加服务', self.add_mcp_server, width=96)
        self.button(actions, '格式化', self.format_mcp, width=84)
        self.button(actions, '校验', self.validate_mcp, width=72)
        self.mcp_text = self.text(self.content, height=12)
        self.mcp_text.configure(font=('Menlo', 11), wrap='none', tabs=('2c',), spacing1=2, spacing3=2)
        self.mcp_text.tag_configure('json-key', foreground='#b7caeb')
        self.mcp_text.tag_configure('json-string', foreground='#a6cfb7')
        self.mcp_text.tag_configure('json-literal', foreground='#d6b68c')
        self.mcp_text.tag_configure('json-error', background='#543342')
        self.mcp_validation = tk.StringVar(value='')
        self.mcp_validation_label = tk.Label(self.content, textvariable=self.mcp_validation, bg=BG, fg=MUT,
                                             font=(FONT_UI, 9), anchor='w')
        self.mcp_validation_label.pack(fill='x', pady=(6, 9))
        controls = self.row(self.content)
        controls.pack_configure(side='bottom', before=self.mcp_text.master)
        self.mcp_validation_label.pack_configure(side='bottom', before=self.mcp_text.master)
        self.button(controls, '读取当前配置', self.read_mcp, width=120)
        self.button(controls, '导入 JSON', self.import_mcp, width=102)
        self.button(controls, '保存草稿', self.save_mcp_draft, width=100)
        self.mcp_apply = self.button(controls, '预览合并', self.sync_mcp, True, width=118)
        self.mcp_apply.pack_configure(side='right', padx=0)
        self._mcp_highlight_id = None
        self._mcp_draft_key = self.extension_key
        self.load_mcp_draft()
        self.mcp_text.bind('<<Modified>>', self.mcp_edited)

    def mcp_draft_path(self, key=None):
        return self.ws.home / 'mcp-drafts' / ((key or self._mcp_draft_key) + '.json')

    def load_mcp_draft(self):
        self._mcp_draft_key = self.extension_key
        path = self.mcp_draft_path()
        legacy = self.ws.home / 'mcp-draft.json'
        if not path.exists() and legacy.is_file() and not (self.ws.home / 'mcp-drafts').exists():
            path = legacy
        text = path.read_text(encoding='utf-8') if path.is_file() else '{\n  "mcpServers": {}\n}\n'
        self.set_mcp_text(text, dirty=False)
        self.status_var.set('编辑 ' + self.ws.client(self.extension_key)['name'] + ' 的草稿；⌘S 保存到本机。')

    def set_mcp_text(self, text, dirty=True):
        self.mcp_text.delete('1.0', 'end'); self.mcp_text.insert('1.0', text)
        self.mcp_text.edit_modified(False)
        self.mcp_dirty = dirty
        self.highlight_mcp()

    def mcp_edited(self, _=None):
        if not self.mcp_text.edit_modified():
            return
        self.mcp_dirty = True
        self.mcp_text.edit_modified(False)
        if self._mcp_highlight_id:
            self.root.after_cancel(self._mcp_highlight_id)
        self._mcp_highlight_id = self.root.after(220, self.highlight_mcp)

    def highlight_mcp(self):
        self._mcp_highlight_id = None
        if not getattr(self, 'mcp_text', None) or not self.mcp_text.winfo_exists():
            return
        text = self.mcp_text.get('1.0', 'end-1c')
        for tag in ['json-key', 'json-string', 'json-literal', 'json-error']:
            self.mcp_text.tag_remove(tag, '1.0', 'end')
        # Bound live highlighting work for large imports.
        for match in re.finditer(r'"(?:[^"\\]|\\.)*"(?=\s*:)|"(?:[^"\\]|\\.)*"|\b(?:true|false|null|\d+)\b', text[:200000]):
            part = match.group()
            tag = 'json-key' if text[match.end():].lstrip().startswith(':') else 'json-string' if part.startswith('"') else 'json-literal'
            self.mcp_text.tag_add(tag, f'1.0+{match.start()}c', f'1.0+{match.end()}c')
        self.validate_mcp(silent=True)

    def validate_mcp(self, silent=False):
        text = self.mcp_text.get('1.0', 'end-1c')
        try:
            obj = parse_servers(text)
            names = list(obj['mcpServers'])
            self.mcp_summary.set(f'{len(names)} 个服务' + ('   ·   ' + '、'.join(names[:5]) if names else '   ·   点“添加服务”开始配置'))
            hidden = '[已隐藏]' in text
            self.mcp_validation.set('含脱敏占位符，请填入实际需要修改的配置。' if hidden else
                                    'JSON 格式正确' + (' · 草稿未保存' if self.mcp_dirty else ' · 草稿已保存到本机'))
            self.mcp_validation_label.configure(fg=AMBER if hidden else GREEN)
            self.mcp_apply.set_enabled(bool(names) and not hidden)
            return obj
        except (ValueError, TypeError) as ex:
            where = f'第 {ex.lineno} 行，第 {ex.colno} 列：' if isinstance(ex, json.JSONDecodeError) else ''
            message = where + str(ex).split(': line')[0]
            self.mcp_validation.set(message)
            self.mcp_validation_label.configure(fg=AMBER)
            self.mcp_summary.set('配置尚未通过校验')
            self.mcp_apply.set_enabled(False)
            if isinstance(ex, json.JSONDecodeError):
                self.mcp_text.tag_add('json-error', f'{ex.lineno}.0', f'{ex.lineno}.end')
                if not silent:
                    self.mcp_text.see(f'{ex.lineno}.0'); self.mcp_text.mark_set('insert', f'{ex.lineno}.{max(0, ex.colno-1)}')
            if not silent:
                self.status_var.set(message)
            return None

    def format_mcp(self):
        obj = self.validate_mcp()
        if obj is not None:
            self.set_mcp_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
            self.status_var.set('JSON 已格式化，可保存草稿或预览合并。')

    def save_mcp_draft(self):
        try:
            text = self.mcp_text.get('1.0', 'end-1c')
            # Drafts intentionally preserve unfinished JSON; validation gates applying.
            atomic(self.mcp_draft_path(), text.encode('utf-8'))
            self.mcp_dirty = False
            self.validate_mcp(silent=True)
            self.status_var.set('已保存 ' + self.ws.client(self._mcp_draft_key)['name'] + ' 的本机草稿')
            return True
        except Exception as ex:
            self.error(ex); return False

    def mcp_path(self):
        key = self.extension_client()
        if key not in MCP_FILES:
            raise ValueError('此客户端尚未适配 MCP JSON')
        return (self.ws.root(key).parent if key == 'claude' else self.ws.root(key)) / MCP_FILES[key]

    def confirm_replace_mcp(self):
        return not self.mcp_dirty or messagebox.askyesno('替换当前编辑内容', '当前有未保存内容，是否替换？可先取消并保存草稿。', parent=self.root)

    def read_mcp(self):
        if not self.confirm_replace_mcp():
            return
        try:
            path = self.mcp_path()
            obj = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {'mcpServers': {}}
            self.set_mcp_text(json.dumps(redacted({'mcpServers': obj.get('mcpServers', {})}), ensure_ascii=False, indent=2))
            self.status_var.set('已读取当前配置；敏感值仅以占位符显示。')
        except Exception as ex:
            self.error(ex)

    def import_mcp(self):
        if not self.confirm_replace_mcp():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[('JSON', '*.json')])
        if path:
            try:
                if Path(path).stat().st_size > 2 * 1024 * 1024:
                    raise ValueError('MCP 配置超过 2 MiB')
                text = Path(path).read_text(encoding='utf-8-sig'); parse_servers(text)
                self.set_mcp_text(text)
            except Exception as ex:
                self.error(ex)

    def sync_mcp(self):
        try:
            text = self.mcp_text.get('1.0', 'end-1c')
            parse_servers(text, allow_empty=False)
            if '[已隐藏]' in text:
                raise ValueError('请填入需要新增或修改的服务，不能写入脱敏占位符')
            self.confirm_changes(self.ws.mcp_plan(self.extension_client(), text), 'MCP 配置合并', 'mcp')
        except Exception as ex:
            self.error(ex)

    def add_mcp_server(self):
        win = tk.Toplevel(self.root); win.title('添加 MCP 服务'); win.configure(bg=BG)
        win.geometry('510x395'); win.transient(self.root); win.grab_set()
        frame = tk.Frame(win, bg=BG, padx=24, pady=20); frame.pack(fill='both', expand=True)
        self.label(frame, '添加 MCP 服务', 17).pack(anchor='w', pady=(0, 12))
        variables = {k: tk.StringVar(value=v) for k, v in [('name', ''), ('type', '本地命令'), ('address', ''), ('args', '[]')]}
        for key, label in [('name', '服务名称'), ('type', '连接方式'), ('address', '命令 / URL'), ('args', '参数数组（本地命令）')]:
            self.label(frame, label, 9, True).pack(anchor='w', pady=(7, 4))
            field = ttk.Combobox(frame, textvariable=variables[key], values=['本地命令', 'HTTP 服务'], state='readonly') if key == 'type' else ttk.Entry(frame, textvariable=variables[key])
            field.pack(fill='x')
        self.add_server_vars = variables
        def add():
            try:
                obj = parse_servers(self.mcp_text.get('1.0', 'end-1c'))
                name = variables['name'].get().strip(); address = variables['address'].get().strip()
                if not name or not address:
                    raise ValueError('请填写服务名称和命令 / URL')
                if name in obj['mcpServers']:
                    raise ValueError('服务名称已存在，请换一个名称或直接编辑原服务')
                if variables['type'].get() == 'HTTP 服务':
                    if not address.startswith(('https://', 'http://')):
                        raise ValueError('URL 需以 https:// 或 http:// 开头')
                    server = {'url': address}
                else:
                    args = json.loads(variables['args'].get())
                    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
                        raise ValueError('参数必须是字符串数组，例如 ["server.js"]')
                    server = {'command': address, 'args': args}
                obj['mcpServers'][name] = server
                self.set_mcp_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
                win.destroy()
            except Exception as ex:
                messagebox.showerror('无法添加服务', str(ex), parent=win)
        self.add_server_action = add
        controls = self.row(frame)
        self.button(controls, '添加到草稿', add, True, width=118)
        self.button(controls, '取消', win.destroy, width=84)
