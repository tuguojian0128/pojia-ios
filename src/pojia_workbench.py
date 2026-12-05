"""Native offline workspace: vocabulary, presets, clients, extensions and backups."""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

import pojia_engine as engine
from pojia_ui import capsule, FONT_UI, TK_SCALING
from pojia_workspace import Workspace, SKILL_DIRS, MCP_FILES, redacted
from pojia_log import LogPanel

from pojia_widgets import (BG, SIDEBAR, CARD, FIELD, FG, MUT, BLUE, BORDER, GREEN, AMBER,
                           ROW_ALT, SELECT, Pill, Navigation, ToggleSwitch, SearchField,
                           apply_style, short_path)

KINDS = {"phrase": "词条", "term": "术语", "preset": "组合预设", "resource": "原包资料"}
CLIENT_PRIORITY = {key: i for i, key in enumerate(
    ('codex', 'claude', 'workbuddy', 'workbuddy_ai', 'doubao', 'qwen', 'cursor'))}


from pojia_extensions import ExtensionsPage


class Workbench(ExtensionsPage):
    def __init__(self, root, workspace=None):
        self.root = root
        self.ws = workspace or Workspace(engine)
        self.library = self.ws.library
        self.busy, self.page = False, ""
        self._busy_client = None
        self.client_switches = {}
        self.client_states = {}
        self._switch_position_job = None
        self.results = queue.Queue()
        self.editor_record, self.editor_items = None, []
        self.dirty = False
        self.mcp_dirty = False
        self.extension_tab = "skills"
        self.extension_key = "claude"
        self.last_client = "codex"
        self.client_dirty = False
        self.client_settings_window = None
        self.client_path_window = None
        self._loading_client = False
        self._client_values = None
        self.buttons, self.nav = {}, {}
        root.title(f"{engine.APP_NAME} v{engine.APP_VER} · 词库工作台")
        width, height = min(1120, root.winfo_screenwidth() - 40), min(820, root.winfo_screenheight() - 95)
        root.geometry(f"{width}x{height}")
        root.minsize(920, 660)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.tk.call("tk", "scaling", TK_SCALING)
        self._style()
        self._layout()
        self.show("clients")
        self.log_status(engine.APP_NAME + '已就绪')
        self._poll_id = root.after(80, self._poll)
        self._client_refresh_id = root.after(1800, self.poll_client_states)

    def _style(self):
        self.style = apply_style(self.root)

    def label(self, parent, text, size=10, muted=False):
        return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=MUT if muted else FG,
                        font=(FONT_UI, size, "bold" if size >= 12 else "normal"), anchor="w", justify="left")

    def row(self, parent):
        frame = tk.Frame(parent, bg=parent.cget("bg"))
        frame.pack(fill="x", pady=4)
        return frame

    def button(self, parent, label, fn, primary=False, width=108, key=None):
        b = Pill(parent, label, fn, primary, width)
        b.pack(side="left", padx=(0, 7))
        if key:
            self.buttons[key] = b
        return b

    def text(self, parent, height=10, readonly=False):
        box = tk.Frame(parent, bg=parent.cget("bg"))
        box.pack(fill="both", expand=True, pady=4)
        t = tk.Text(box, bg=FIELD, fg=FG, insertbackground=FG, selectbackground="#354c71",
                    wrap="word", bd=0, padx=12, pady=10, font=(FONT_UI, 11), height=height,
                    undo=True, highlightthickness=1, highlightbackground=BORDER, highlightcolor=BLUE,
                    spacing1=3, spacing3=3)
        scroll = ttk.Scrollbar(box, command=t.yview)
        t.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y"); t.pack(fill="both", expand=True)
        if readonly:
            t.configure(state="disabled")
        return t

    def tree(self, parent, columns, widths, height=10):
        f = tk.Frame(parent, bg=parent.cget("bg"))
        f.pack(fill="both", expand=True)
        t = ttk.Treeview(f, columns=columns, show="headings", height=height, selectmode="browse")
        t.tag_configure('odd', background=ROW_ALT)
        t.tag_configure('even', background=FIELD)
        for col, w in zip(columns, widths):
            t.heading(col, text=col, anchor='w'); t.column(col, width=w, minwidth=65, stretch=True)
        def scroll(*args):
            t.yview(*args)
            if t is getattr(self, 'client_tree', None):
                self.schedule_client_switches()
        sb = ttk.Scrollbar(f, command=scroll)
        def scrolled(*args):
            sb.set(*args)
            if t is getattr(self, 'client_tree', None):
                self.schedule_client_switches()
        t.configure(yscrollcommand=scrolled)
        sb.pack(side="right", fill="y"); t.pack(fill="both", expand=True)
        return t

    def _layout(self):
        sidebar = tk.Frame(self.root, bg=SIDEBAR, width=190)
        sidebar.pack(side='left', fill='y'); sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=SIDEBAR, padx=22, pady=24); brand.pack(fill='x')
        self.label(brand, engine.APP_NAME, 16).pack(anchor='w')
        self.label(brand, '词库与客户端', 9, True).pack(anchor='w', pady=(5, 0))
        tk.Frame(sidebar, bg=BORDER, height=1).pack(fill='x', padx=22, pady=(0, 18))
        for key, label in [('clients', '客户端'), ('library', '词库'), ('presets', '组合预设'),
                           ('extensions', '技能与 MCP'), ('backups', '备份与诊断')]:
            button = Navigation(sidebar, label, key, lambda k=key: self.show(k))
            button.pack(pady=3, padx=12); self.nav[key] = button
        bottom = tk.Frame(sidebar, bg=SIDEBAR, padx=22, pady=22); bottom.pack(side='bottom', fill='x')
        tk.Label(bottom, text='●  本地运行', bg=SIDEBAR, fg=GREEN, font=(FONT_UI, 9)).pack(anchor='w')
        self.label(bottom, 'v' + engine.APP_VER, 9, True).pack(anchor='w', pady=(6, 0))
        workspace = tk.Frame(self.root, bg=BG); workspace.pack(fill='both', expand=True)
        header = tk.Frame(workspace, bg=BG, padx=24, pady=12); header.pack(fill='x')
        self.breadcrumb = tk.StringVar(value='工作台  /  客户端')
        actions = tk.Frame(header, bg=BG); actions.pack(side='right')
        for label, fn, primary in [('全部破甲', self.apply_all, True), ('全部还原', self.restore_all, False),
                                   ('全部检测', self.detect_all, False)]:
            self.button(actions, label, fn, primary, width=100, key=label)
        self.header_context = tk.Frame(header, bg=BG)
        self.header_context.pack(side='left', fill='x', expand=True)
        tk.Frame(workspace, bg=BORDER, height=1).pack(fill='x')
        self.status_var = tk.StringVar(value='先选词条组成预设，预览后应用到客户端。')
        self.log_panel = LogPanel(workspace, self.ws.engine.log, self.ws.engine.LOG_DIR / 'pojia.log', self.status_var)
        self.log_panel.pack(fill='x', side='bottom', padx=24, pady=(10, 14))
        self.content = tk.Frame(workspace, bg=BG)
        self.content.pack(fill='both', expand=True, padx=24, pady=(16, 0))
        self.root.bind('<MouseWheel>', self.scroll_editor, add='+')
        self.root.bind('<Command-s>', self.shortcut_save)
        self.root.bind('<Control-s>', self.shortcut_save)
        self.root.bind('<Command-f>', self.shortcut_search)
        self.root.bind('<Control-f>', self.shortcut_search)
        self.root.bind('<Configure>', self.resize_log_panel, add='+')

    def resize_log_panel(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        height = max(210, min(300, int(self.root.winfo_height() * .34))) if self.page == 'clients' else 140
        if self.log_panel.cget('height') != height:
            self.log_panel.configure(height=height)

    def heading(self, title, description):
        self.label(self.content, title, 16).pack(anchor='w')
        self.label(self.content, description, 9, True).pack(anchor='w', pady=(4, 10))

    def shortcut_save(self, _=None):
        if self.page in {'library', 'presets'}:
            self.save_record()
        elif self.page == 'extensions' and getattr(self, 'extension_tab', '') == 'mcp':
            self.save_mcp_draft()
        elif self.page == 'clients':
            if self.client_settings_window and self.client_settings_window.winfo_exists():
                self.save_client()
        return 'break'

    def shortcut_search(self, _=None):
        entry = getattr(self, 'search_entry', None)
        if entry and entry.winfo_exists():
            entry.focus_set(); entry.selection_range(0, 'end')
        return 'break'

    def scroll_editor(self, event):
        canvas = getattr(self, 'editor_canvas', None)
        if canvas and canvas.winfo_exists() and str(event.widget).startswith(str(canvas)):
            if isinstance(event.widget, (tk.Text, tk.Listbox, ttk.Treeview)):
                return
            delta = int(event.delta)
            if delta:
                canvas.yview_scroll(-1 if delta > 0 else 1, 'units')

    def guard(self):
        if self.busy:
            self.status_var.set("当前操作处理中，请稍候")
            return False
        if self.client_dirty:
            choice = messagebox.askyesnocancel('未保存的客户端配置', '保存当前客户端配置后再离开？', parent=self.root)
            if choice is None:
                return False
            if choice and not self.save_client():
                return False
            self.client_dirty = False
        if self.mcp_dirty:
            choice = messagebox.askyesnocancel('未保存的 MCP 草稿', '保存当前 MCP 草稿后再离开？', parent=self.root)
            if choice is None:
                return False
            if choice and not self.save_mcp_draft():
                return False
            self.mcp_dirty = False
        if self.dirty:
            choice = messagebox.askyesnocancel("未保存的词条", "保存当前修改后再离开？", parent=self.root)
            if choice is None:
                return False
            if choice and not self.save_record():
                return False
            self.dirty = False
        return True

    def close(self):
        if self.guard():
            self.root.after_cancel(self._poll_id)
            self.root.after_cancel(self._client_refresh_id)
            if self._switch_position_job:
                self.root.after_cancel(self._switch_position_job)
            self.root.destroy()

    def show(self, page):
        if not self.guard():
            return
        job = getattr(self, '_mcp_highlight_id', None)
        if job:
            self.root.after_cancel(job)
            self._mcp_highlight_id = None
        if self._switch_position_job:
            self.root.after_cancel(self._switch_position_job)
            self._switch_position_job = None
        self.page = page
        self.dismiss_client_settings()
        self.resize_log_panel()
        self.content.pack_configure(pady=(12 if page == 'clients' else 16, 0))
        self.breadcrumb.set("工作台  /  " + {"clients":"客户端", "library":"词库", "presets":"组合预设", "extensions":"技能与 MCP", "backups":"备份与诊断"}[page])
        for child in self.header_context.winfo_children():
            child.destroy()
        if page != 'clients':
            tk.Label(self.header_context, textvariable=self.breadcrumb, bg=BG, fg=MUT,
                     font=(FONT_UI, 10)).pack(side='left')
        self.buttons = {k:v for k,v in self.buttons.items() if k.startswith("全部")}
        self.editor_record = None
        self.status_var.set({"clients":"目录自动识别；单击目录可修改，单击预设可配置。", "library":"选择词条编辑正文，也可以导入已有资料。", "presets":"选择词条组成预设，预览完整正文后再应用。", "extensions":"选择技能或 MCP 配置，管理各客户端的扩展。", "backups":"查看操作批次和备份完整性，按时间顺序还原。"}[page])
        for child in self.content.winfo_children():
            child.destroy()
        for key, button in self.nav.items():
            button.set_active(key == page)
        {"clients": self.clients_page, "library": self.library_page, "presets": self.library_page,
         "extensions": self.extensions_page, "backups": self.backups_page}[page]()

    def log_status(self, message, level=logging.INFO):
        self.status_var.set(str(message)[:180])
        self.ws.engine.log.log(level, str(message))
        self.log_panel.drain()

    def error(self, error):
        self.log_status(error, logging.ERROR)
        messagebox.showerror("操作未完成", str(error), parent=self.root)

    def run(self, message, fn):
        if self.busy:
            self.status_var.set("当前操作处理中，请稍候")
            return
        self.busy = True; self.log_status(message)
        if self.page == 'clients':
            self.position_client_switches()
        def worker():
            try:
                self.results.put((True, fn()))
            except Exception as ex:
                self.results.put((False, str(ex)))
        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        self.log_panel.drain()
        try:
            while True:
                ok, result = self.results.get_nowait()
                self.busy = False
                self._busy_client = None
                if ok:
                    if self.page == "clients":
                        self.refresh_clients()
                    if self.page == "backups":
                        self.refresh_backups()
                    self.log_status(result.get("message", str(result)) if isinstance(result, dict) else str(result))
                else:
                    if self.page == 'clients':
                        self.refresh_clients()
                        self.position_client_switches()
                        self.root.update_idletasks()
                    self.error(result)
        except queue.Empty:
            pass
        self._poll_id = self.root.after(80, self._poll)

    def dialog(self, title, text, action=None):
        win = tk.Toplevel(self.root); win.title(title); win.configure(bg=BG)
        win.geometry("820x600"); win.transient(self.root)
        win.grab_set()
        frame = tk.Frame(win, bg=BG, padx=16, pady=12); frame.pack(fill="both", expand=True)
        self.label(frame, title, 15).pack(anchor="w", pady=6)
        view = self.text(frame)
        view.insert("1.0", text); view.configure(state="disabled")
        row = self.row(frame)
        self.button(row, "复制", lambda: self.copy(text))
        if action:
            def apply():
                win.destroy(); action()
            self.button(row, "确认写入", apply, True)
        self.button(row, "关闭", win.destroy)
        return win

    def copy(self, text):
        self.root.clipboard_clear(); self.root.clipboard_append(text)
        self.status_var.set("已复制到剪贴板")

    def selected_client(self):
        selection = self.client_tree.selection()
        if not selection:
            raise ValueError("先选择一个客户端")
        return selection[0]

    def clients_page(self):
        tools = self.row(self.content)
        self.client_query = tk.StringVar()
        self.client_filter = tk.StringVar(value='全部客户端')
        self.client_filter_box = ttk.Combobox(self.header_context, textvariable=self.client_filter,
                     values=['全部客户端', '已检测到目录', '未检测到目录', '规则已写入'], state='readonly', width=15)
        self.client_filter_box.pack(side='left', padx=(0, 8))
        self.client_refresh_button = self.button(self.header_context, '重新检测', self.refresh_clients, width=100)
        self.client_summary = tk.StringVar()
        tk.Label(tools, textvariable=self.client_summary, bg=BG, fg=MUT, anchor='e',
                 font=(FONT_UI, 9)).pack(side='right', padx=(14, 0))
        self.search_entry = SearchField(tools, self.client_query, '搜索客户端或预设…', width=22)
        self.search_entry.pack(side='left', fill='x', expand=True)
        self.client_tree = self.tree(self.content, ("客户端", "目录", "预设", "状态", "开关"), (150, 160, 115, 140, 74), height=7)
        self.client_tree.column('开关', width=74, minwidth=74, stretch=False, anchor='center')
        self.client_tree.bind("<<TreeviewSelect>>", self.load_client)
        self.client_tree.bind('<<TreeviewSelect>>', lambda _: self.schedule_client_switches(), add='+')
        self.client_tree.bind('<Configure>', lambda _: self.schedule_client_switches(), add='+')
        self.client_tree.bind('<Button-1>', self.client_cell_clicked, add='+')
        self.client_tree.bind('<Motion>', self.client_cell_hover)
        self.client_tree.bind('<Leave>', lambda _: self.client_tree.configure(cursor=''))
        self.client_tree.bind('<Return>', lambda _: self.open_client_settings())
        self.client_tree.configure(show="tree headings")
        self.client_tree.column('#0', width=54, minwidth=54, stretch=False)
        self.client_tree.heading('#0', text='')
        self.client_empty = tk.Frame(self.client_tree, bg=FIELD, padx=18, pady=14)
        self.label(self.client_empty, '没有匹配的客户端', 12).pack()
        self.label(self.client_empty, '调整关键词或左上角的筛选条件', 9, True).pack(pady=(6, 0))
        self.client_logos = {}
        for c in self.ws.clients:
            path = engine.RES / 'assets' / 'logos' / (c.get('logo', c['key']) + '.png')
            if path.is_file():
                try:
                    logo = tk.PhotoImage(file=str(path))
                    self.client_logos[c['key']] = logo.subsample(max(1, round(logo.width() / 28)))
                except tk.TclError as ex:
                    engine.log.warning('%s 图标读取失败：%s', c['name'], ex)
            else:
                engine.log.warning('%s 图标资源缺失：%s', c['name'], path.name)
        footer = self.row(self.content)
        footer.pack_configure(side='bottom', before=self.client_tree.master)
        self.button(footer, '客户端设置', self.open_client_settings, width=108, key='客户端设置').pack_configure(side='right', padx=0)
        self.client_usage = self.label(footer, '', 9, True)
        self.client_usage.configure(width=1)
        self.client_usage.pack(side='left', fill='x', expand=True, padx=(0, 10))
        self.client_path = tk.StringVar()
        self.client_preset = tk.StringVar()
        self.preset_choices = {"原包规则": "", **{r["name"] + " · " + r["id"][:12]: r["id"] for r in self.library.list(kind="preset")}}
        self.client_variables = tk.StringVar(value="{}")
        self.client_query.trace_add('write', lambda *_: self.refresh_clients())
        self.client_filter.trace_add('write', lambda *_: self.refresh_clients())
        for var in [self.client_path, self.client_preset, self.client_variables]:
            var.trace_add('write', self.mark_client_dirty)
        self.refresh_clients()
        if self.client_tree.exists(self.last_client):
            self.client_tree.selection_set(self.last_client)
        self.load_client()

    def refresh_clients(self):
        selected = self.client_tree.selection()
        for switch in self.client_switches.values():
            if switch.winfo_exists():
                switch.destroy()
        self.client_switches = {}
        self.client_states = {}
        self.client_all_states = {}
        self.client_tree.delete(*self.client_tree.get_children())
        words = self.client_query.get().casefold().split()
        mode = self.client_filter.get()
        count = 0
        for c in sorted(self.ws.clients, key=lambda c: CLIENT_PRIORITY.get(c['key'], len(CLIENT_PRIORITY))):
            info = self.ws.inspect(c['key'])
            self.client_all_states[c['key']] = info
            try:
                preset = self.library.get(info['preset'])['name'] if info['preset'] else '原包规则'
            except ValueError:
                preset = '预设缺失，请重新选择'
            if not all(w in (c['name'] + ' ' + c['key'] + ' ' + preset).casefold() for w in words):
                continue
            on = self.client_rules_on(info)
            if mode == '已检测到目录' and not info['detected'] or mode == '未检测到目录' and info['detected'] or mode == '规则已写入' and not on:
                continue
            state = '已写入 · 待核实加载' if info['written'] else '有变更，待应用' if info['needs_apply'] else '原包规则已存在' if info['legacy'] else '可以配置' if info['detected'] else '未找到目录'
            self.client_tree.insert('', 'end', iid=c['key'], image=self.client_logos.get(c['key'], ''),
                                    values=(c['name'], short_path(self.ws.root(c['key'])), preset, state, ''),
                                    tags=('odd' if count % 2 else 'even',))
            self.client_states[c['key']] = info
            self.client_switches[c['key']] = ToggleSwitch(self.client_tree, lambda k=c['key']: self.toggle_client(k))
            count += 1
        keep = [k for k in selected if self.client_tree.exists(k)]
        if keep:
            self.client_tree.selection_set(keep)
        elif self.client_tree.exists(self.last_client):
            self.client_tree.selection_set(self.last_client)
        elif self.client_tree.get_children() and not self.client_dirty:
            self.client_tree.selection_set(self.client_tree.get_children()[0])
        self.status_var.set(f'显示 {count} 个客户端 · 单击目录修改路径，单击预设打开设置')
        if count:
            self.client_empty.place_forget()
        else:
            self.client_empty.place(relx=.5, rely=.5, anchor='center')
        self.update_client_summary()
        self.schedule_client_switches()

    def update_client_summary(self):
        infos = self.client_all_states.values()
        self.client_summary.set(f"{len(self.client_states)} 个客户端  ·  "
                                f"{sum(bool(i['detected']) for i in infos)} 已发现  ·  "
                                f"{sum(self.client_rules_on(i) for i in infos)} 已启用")

    @staticmethod
    def client_rules_on(info):
        return bool(info['written'] or info['legacy'] or info.get('rules_active'))

    def schedule_client_switches(self):
        if self._switch_position_job:
            return
        self._switch_position_job = self.root.after_idle(self.position_client_switches)

    def position_client_switches(self):
        self._switch_position_job = None
        tree = getattr(self, 'client_tree', None)
        if self.page != 'clients' or not tree or not tree.winfo_exists():
            return
        selected = set(tree.selection())
        for key, switch in self.client_switches.items():
            if not switch.winfo_exists():
                continue
            rect = tree.bbox(key, '开关') if tree.exists(key) else ()
            if not rect:
                switch.place_forget()
                continue
            x, y, width, height = rect
            if y < 0 or y + height > tree.winfo_height():
                switch.place_forget()
                continue
            info = self.client_states[key]
            tags = tree.item(key, 'tags')
            background = SELECT if key in selected else ROW_ALT if 'odd' in tags else FIELD
            switch.set_state(self.client_rules_on(info), pending=self._busy_client == key,
                             enabled=not self.busy and (info['detected'] or self.client_rules_on(info)),
                             background=background)
            switch.place(x=x + (width - 54) // 2, y=y + (height - 30) // 2, width=54, height=30)
            tk.Misc.lift(switch)

    def toggle_client(self, key):
        if self.busy:
            self.status_var.set('当前操作处理中，请稍候')
            return
        if not self.guard():
            return
        try:
            info = self.ws.inspect(key)
            enabled = not self.client_rules_on(info)
            if enabled and not info['detected']:
                raise ValueError(self.ws.client(key)['name'] + '：未找到配置目录，请先选择目录')
            self.client_tree.selection_set(key)
            self.load_client()
            name = self.ws.client(key)['name']
            self._busy_client = key
            self.run(('正在破甲：' if enabled else '正在还原：') + name,
                     lambda: self.ws.set_rules_enabled(key, enabled))
        except Exception as ex:
            self._busy_client = None
            self.refresh_clients()
            self.error(ex)

    def poll_client_states(self):
        try:
            if self.page == 'clients' and not self.busy:
                for key in list(self.client_all_states):
                    try:
                        info = self.ws.inspect(key)
                        self.client_all_states[key] = info
                        if key not in self.client_states:
                            continue
                        self.client_states[key] = info
                        values = list(self.client_tree.item(key, 'values'))
                        values[3] = '已写入 · 待核实加载' if info['written'] else '有变更，待应用' if info['needs_apply'] else '原包规则已存在' if info['legacy'] else '可以配置' if info['detected'] else '未找到目录'
                        self.client_tree.item(key, values=values)
                    except (OSError, ValueError):
                        pass
                self.schedule_client_switches()
                self.update_client_summary()
        finally:
            self._client_refresh_id = self.root.after(1800, self.poll_client_states)

    def mark_client_dirty(self, *_):
        if not self._loading_client and self._client_values is not None:
            values = (self.client_path.get(), self.client_preset.get(), self.client_variables.get())
            self.client_dirty = values != self._client_values

    def load_client(self, _=None):
        try:
            key = self.selected_client()
            if key != self.last_client and self.client_dirty:
                old = self.last_client
                self.client_tree.selection_set(old) if self.client_tree.exists(old) else None
                if not self.guard():
                    return
                if self.client_tree.exists(key):
                    self.client_tree.selection_set(key)
            if key == self.last_client and self.client_dirty:
                return
            self.last_client = key
            self._loading_client = True
            setting = self.ws.settings['clients'].get(key, {})
            self.client_path.set(setting.get('root', ''))
            choice = next((n for n, k in self.preset_choices.items() if k == setting.get('preset', '')), '原包规则')
            self.client_preset.set(choice)
            self.client_variables.set(json.dumps(setting.get('variables', {}), ensure_ascii=False))
            self._client_values = (self.client_path.get(), self.client_preset.get(), self.client_variables.get())
            self.client_dirty = False
            usage = self.ws.client(key).get('usage', '')
            self.client_usage.configure(text=usage or '路径自动识别 · 单击目录修改路径 · 单击预设打开设置')
            self.update_client_summary()
        except ValueError:
            pass
        finally:
            self._loading_client = False

    def client_cell_hover(self, event):
        editable = self.client_tree.identify_region(event.x, event.y) == 'cell' and \
            self.client_tree.identify_column(event.x) in {'#2', '#3'}
        self.client_tree.configure(cursor='hand2' if editable and not self.busy else '')

    def client_cell_clicked(self, event):
        tree = self.client_tree
        key, column = tree.identify_row(event.y), tree.identify_column(event.x)
        if key and tree.identify_region(event.x, event.y) == 'cell' and column in {'#2', '#3'}:
            if column == '#2':
                self.edit_client_path(key)
            else:
                self.open_client_settings(key)
            return 'break'

    def select_client_for_edit(self, key=None):
        if not self.guard():
            return None
        key = key or self.selected_client()
        self.client_tree.selection_set(key)
        self.load_client()
        return key

    def edit_client_path(self, key=None):
        try:
            key = self.select_client_for_edit(key)
            if key is None:
                return
            if self.client_path_window and self.client_path_window.winfo_exists():
                self.client_path_window.lift(); return
            win = tk.Toplevel(self.root)
            self.client_path_window = win
            win.title(self.ws.client(key)['name'] + ' · 配置目录')
            win.configure(bg=BG); win.geometry('650x250'); win.minsize(540, 250)
            win.transient(self.root); win.grab_set()
            shell = tk.Frame(win, bg=BG, padx=22, pady=18); shell.pack(fill='both', expand=True)
            self.label(shell, '配置目录', 14).pack(anchor='w')
            self.label(shell, '默认自动识别，也可指定实际使用的客户端配置目录。', 9, True).pack(anchor='w', pady=(6, 10))
            automatic = str(self.ws.automatic_root(key).expanduser().absolute())
            self.path_draft = tk.StringVar(value=str(self.ws.root(key)))
            row = self.row(shell)
            entry = ttk.Entry(row, textvariable=self.path_draft)
            entry.pack(side='left', fill='x', expand=True, padx=(0, 8))
            def browse():
                current = Path(self.path_draft.get()).expanduser()
                chosen = filedialog.askdirectory(parent=win, title='选择客户端配置目录',
                                                initialdir=str(current) if current.is_dir() else str(Path.home()))
                if chosen:
                    self.path_draft.set(chosen)
            self.button(row, '选择文件夹', browse, width=100)
            automatic_label = self.label(shell, '自动识别：' + automatic, 9, True)
            automatic_label.configure(wraplength=590)
            automatic_label.pack(fill='x', pady=(3, 10))
            actions = self.row(shell)
            def close():
                self.client_path_window = None
                win.destroy()
            def save():
                try:
                    raw = self.path_draft.get().strip()
                    path = Path(raw).expanduser().absolute() if raw else Path(automatic)
                    if raw and path != Path(automatic) and not path.is_dir():
                        raise ValueError('选择的配置目录不存在，请选择已有文件夹')
                    self.ws.configure(key, root='' if path == Path(automatic) else str(path))
                    self.client_dirty = False
                    self.load_client(); self.refresh_clients()
                    self.log_status(self.ws.client(key)['name'] + '：已保存配置目录 ' + str(self.ws.root(key)))
                    close()
                except Exception as ex:
                    self.error(ex)
            self.path_auto_button = self.button(actions, '恢复自动识别', lambda: self.path_draft.set(automatic), width=126)
            self.path_save_button = self.button(actions, '保存路径', save, True, width=100)
            self.path_cancel_button = self.button(actions, '取消', close, width=76)
            win.protocol('WM_DELETE_WINDOW', close)
            entry.focus_set(); entry.selection_range(0, 'end')
        except Exception as ex:
            self.error(ex)

    def dismiss_client_settings(self):
        win = self.client_settings_window
        self.client_settings_window = None
        if win and win.winfo_exists():
            win.destroy()

    def open_client_settings(self, key=None):
        try:
            key = self.select_client_for_edit(key)
            if key is None:
                return
            if self.client_settings_window and self.client_settings_window.winfo_exists():
                self.client_settings_window.lift(); return
            win = tk.Toplevel(self.root)
            self.client_settings_window = win
            win.title(self.ws.client(key)['name'] + ' · 客户端设置')
            win.configure(bg=BG); win.geometry('650x340'); win.minsize(580, 340)
            win.transient(self.root); win.grab_set()
            shell = tk.Frame(win, bg=BG, padx=22, pady=18); shell.pack(fill='both', expand=True)
            self.label(shell, self.ws.client(key)['name'] + '  设置', 14).pack(anchor='w')
            path_label = self.label(shell, '配置目录：' + str(self.ws.root(key)), 9, True)
            path_label.configure(wraplength=590)
            path_label.pack(fill='x', pady=(8, 10))
            usage = self.ws.client(key).get('usage', '')
            if usage:
                label = self.label(shell, usage, 9, True); label.configure(wraplength=590)
                label.pack(fill='x', pady=(0, 8))
            row = self.row(shell)
            self.label(row, '当前预设', 9, True).pack(side='left', padx=(0, 10))
            ttk.Combobox(row, textvariable=self.client_preset, values=list(self.preset_choices),
                         state='readonly').pack(side='left', fill='x', expand=True)
            row = self.row(shell)
            self.label(row, '变量 JSON', 9, True).pack(side='left', padx=(0, 10))
            ttk.Entry(row, textvariable=self.client_variables).pack(side='left', fill='x', expand=True)
            actions = self.row(shell)
            self.button(actions, '保存配置', lambda: self.save_client() and self.dismiss_client_settings(), key='保存客户端')
            self.button(actions, '预览并应用', self.apply_selected, True, width=120, key='应用客户端')
            self.button(actions, '还原此客户端', lambda: (self.close_client_settings() and self.restore_selected()), width=120)
            actions = self.row(shell)
            self.button(actions, '详细检测', lambda: self.close_client_settings() and self.inspect_selected())
            self.button(actions, '核实加载', lambda: self.close_client_settings() and self.loading_evidence(), width=90)
            self.button(actions, '关闭', self.close_client_settings, width=76)
            win.protocol('WM_DELETE_WINDOW', self.close_client_settings)
        except Exception as ex:
            self.error(ex)

    def close_client_settings(self):
        if not self.guard():
            return False
        self.client_dirty = False
        self.load_client()
        self.dismiss_client_settings()
        return True

    def save_client(self):
        try:
            key = self.last_client
            self.ws.configure(key, root=self.client_path.get(), preset=self.preset_choices[self.client_preset.get()],
                              variables=json.loads(self.client_variables.get()))
            self.client_dirty = False
            self._client_values = (self.client_path.get(), self.client_preset.get(), self.client_variables.get())
            self.refresh_clients(); self.log_status("配置已保存；可在客户端设置中预览并应用")
            return True
        except Exception as ex:
            self.error(ex); return False

    def confirm_changes(self, changes, label, kind='rules'):
        count = sum(c["before"] != c["after"] for c in changes)
        self.dialog(f"{label} · {count} 个文件有变化", self.ws.preview(changes),
                    lambda: self.run("正在备份、写入并回读…", lambda: self.ws.apply(changes, label, kind)))

    def apply_selected(self):
        if not self.save_client():
            return
        self.dismiss_client_settings()
        try:
            key = self.last_client
            self.confirm_changes(self.ws.plan(key), self.ws.client(key)["name"] + " 预设 / 规则")
        except Exception as ex:
            self.error(ex)

    def restore_selected(self):
        try:
            key = self.selected_client()
            if messagebox.askyesno("还原", "按新批次记录还原此客户端？手工修改冲突时将停止。", parent=self.root):
                self.run("正在检查备份并还原…", lambda: self.ws.restore_client(key))
        except Exception as ex:
            self.error(ex)

    def inspect_selected(self):
        try:
            self.dialog("客户端检测", json.dumps(self.ws.inspect(self.selected_client()), ensure_ascii=False, indent=2))
        except Exception as ex:
            self.error(ex)

    def loading_evidence(self):
        path = filedialog.askopenfilename(parent=self.root, title="选择客户端导出的会话 JSONL；仅检查指令元数据",
                                          filetypes=[('会话 JSONL', '*.jsonl'), ('全部', '*')])
        if path:
            try:
                result = self.ws.verify_loading(self.selected_client(), path)
                self.status_var.set(result['message'])
            except Exception as ex:
                self.error(ex)

    def apply_all(self):
        if not self.guard():
            return
        changes, skipped = [], []
        try:
            for c in self.ws.clients:
                if not self.ws.root(c["key"]).is_dir():
                    continue
                if c["mode"] == "preset" and not self.ws.settings["clients"].get(c["key"], {}).get("preset"):
                    skipped.append(c["name"] + "（未选择预设）"); continue
                changes.extend(self.ws.plan(c["key"]))
            if not changes:
                raise ValueError("没有可应用的客户端；先检查目录与预设配置")
            if skipped:
                self.status_var.set("跳过：" + "、".join(skipped))
            # One batch per client preserves independent restore semantics.
            self.dialog("全部破甲 · 写入预览", self.ws.preview(changes) + ("\n\n跳过：" + "、".join(skipped) if skipped else ""),
                        lambda: self.run("正在按客户端备份并写入…", lambda: self._apply_grouped(changes)))
        except Exception as ex:
            self.error(ex)

    def _apply_grouped(self, changes):
        results = []
        for key in dict.fromkeys(c["client"] for c in changes):
            results.append(self.ws.apply([c for c in changes if c["client"] == key], "批量规则 · " + key))
        return {"message": f"完成 {len(results)} 个客户端，共 {sum(r['changed'] for r in results)} 个文件"}

    def restore_all(self):
        if not self.guard():
            return
        if messagebox.askyesno("全部还原", "从最近的批次开始还原。遇到手工编辑或坏备份时停止并保留当前文件。", parent=self.root):
            def job():
                n = 0
                for m in self.ws.ledger():
                    if m["status"] in {"applied", "partial", "rollback-conflict", "applying"} and m.get('kind') != 'legacy-restore':
                        n += self.ws.restore(m["id"])["changed"]
                return {"message": f"已还原 {n} 个文件；旧版记录可在备份页单独检查还原"}
            self.run("正在按批次检查并还原…", job)

    def detect_all(self):
        if self.guard():
            try:
                diagnosis = self.ws.diagnose()
                clients = diagnosis['clients']
                self.log_status(f"全部检测完成：发现 {sum(bool(c['detected']) for c in clients)} 个客户端，"
                                f"规则已写入 {sum(bool(c['written'] or c['legacy']) for c in clients)} 个")
                self.dialog("全部检测 · 文件状态与加载状态分开", json.dumps(diagnosis, ensure_ascii=False, indent=2))
            except Exception as ex:
                self.error(ex)

    def library_page(self):
        self.heading("组合预设" if self.page == "presets" else "词库", "把常用表达整理成词条，让每次交付都有自己的标准。")
        tools = self.row(self.content)
        self.query = tk.StringVar(); self.category = tk.StringVar(value="全部分类")
        self.record_kind = tk.StringVar(value="组合预设" if self.page == "presets" else "全部类型")
        self.resources_var = tk.BooleanVar(value=False)
        self.search_entry = SearchField(tools, self.query, '搜索名称、正文或标签…', width=20)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        categories = sorted({r["category"] for r in self.library.list()})
        ttk.Combobox(tools, textvariable=self.category, values=["全部分类"] + categories, state="readonly", width=13).pack(side="left", padx=4)
        ttk.Combobox(tools, textvariable=self.record_kind, values=["全部类型"] + list(KINDS.values()), state="readonly", width=11).pack(side="left", padx=4)
        ttk.Checkbutton(tools, text="原包资料", variable=self.resources_var, command=self.refresh_library).pack(side="left")
        tools = self.row(self.content)
        for text, fn in [("新建词条", lambda: self.new_record("phrase")), ("新建术语", lambda: self.new_record("term")),
                         ("新建预设", lambda: self.new_record("preset")), ("导入", self.import_records),
                         ("导出", self.export_menu), ("回收站", self.trash_records)]:
            self.button(tools, text, fn, width=94, key=text)
        panes = tk.PanedWindow(self.content, orient="horizontal", bg=BG, sashwidth=8, bd=0)
        panes.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(panes, bg=BG); right_shell = tk.Frame(panes, bg=CARD, padx=14, pady=12)
        panes.add(left, minsize=170, width=230); panes.add(right_shell, minsize=400)
        editor_footer = tk.Frame(right_shell, bg=CARD)
        editor_footer.pack(side='bottom', fill='x', pady=(8, 0))
        self.editor_footer = editor_footer
        self.editor_canvas = tk.Canvas(right_shell, bg=CARD, highlightthickness=0)
        scrollbar = ttk.Scrollbar(right_shell, command=self.editor_canvas.yview)
        self.editor_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y'); self.editor_canvas.pack(fill='both', expand=True)
        right = tk.Frame(self.editor_canvas, bg=CARD)
        window = self.editor_canvas.create_window(0, 0, anchor='nw', window=right)
        right.bind('<Configure>', lambda _: self.editor_canvas.configure(scrollregion=self.editor_canvas.bbox('all')))
        self.editor_canvas.bind('<Configure>', lambda e: self.editor_canvas.itemconfigure(window, width=e.width))
        self.record_tree = self.tree(left, ("名称", "类型"), (170, 65))
        self.record_tree.bind("<<TreeviewSelect>>", self.select_record)
        metadata = self.row(right)
        self.fields = {}
        for key, label, w in [("name", "名称", 22), ("category", "分类", 13)]:
            self.label(metadata, label, muted=True).pack(side="left", padx=(0, 5))
            v = tk.StringVar(); self.fields[key] = v
            ttk.Entry(metadata, textvariable=v, width=w).pack(side="left", fill="x", expand=True, padx=(0, 7))
        metadata = self.row(right)
        for key, label in [("tags", "标签"), ("clients", "客户端范围")]:
            self.label(metadata, label, muted=True).pack(side="left", padx=(0, 5))
            v = tk.StringVar(); self.fields[key] = v
            ttk.Entry(metadata, textvariable=v, width=18).pack(side="left", fill="x", expand=True, padx=(0, 7))
        self.label(right, "标签、范围用逗号分隔；范围留空为通用。客户端填写 codex / claude 等 ID。", 8, True).pack(anchor="w")
        self.details_toggle = self.row(right)
        self.details_open = False
        self.details_button = self.button(self.details_toggle, '来源与作者  ＋', self.toggle_record_details, width=142)
        self.source_metadata = tk.Frame(right, bg=CARD)
        for key, label in [('source', '来源'), ('license', '许可'), ('author', '作者')]:
            metadata = self.row(self.source_metadata)
            self.label(metadata, label, 9, True).pack(side='left', padx=(0, 8))
            v = tk.StringVar(); self.fields[key] = v
            ttk.Entry(metadata, textvariable=v).pack(side='left', fill='x', expand=True)
        self.label(right, '正文', 11).pack(anchor='w', pady=(7, 3))
        self.body_editor = self.text(right, height=6)
        self.body_editor.bind("<<Modified>>", self.mark_dirty)
        self.composition_frame = tk.Frame(right, bg=CARD)
        self.composition_frame.pack(fill="x")
        self.label(self.composition_frame, "组合顺序 · 先按此顺序合并，再追加上方正文", 9, True).pack(anchor="w")
        compose_row = self.row(self.composition_frame)
        self.item_list = tk.Listbox(compose_row, height=3, bg=FIELD, fg=FG, selectbackground="#354c71",
                                   bd=0, font=(FONT_UI, 9), exportselection=False)
        self.item_list.pack(side="left", fill="x", expand=True)
        controls = tk.Frame(compose_row, bg=CARD); controls.pack(side="right")
        self.button(controls, "添加", self.pick_items, width=60)
        self.button(controls, "↑", lambda: self.move_item(-1), width=36)
        self.button(controls, "↓", lambda: self.move_item(1), width=36)
        self.button(controls, "移除", self.remove_item, width=60)
        row = self.row(right)
        self.label(row, "变量", muted=True).pack(side="left", padx=(0, 7))
        self.button(row, '填写变量', self.edit_variables, width=88)
        self.fields["variables"] = tk.StringVar(value="{}")
        ttk.Entry(row, textvariable=self.fields["variables"], width=16).pack(side="left", fill="x", expand=True)
        row = self.row(editor_footer)
        for text, fn, primary, w in [("保存", self.save_record, True, 56), ("另存副本", self.clone_record, False, 76),
                                     ("生成预览", self.preview_record, False, 76), ("编辑历史", self.record_history, False, 76),
                                     ("删除", self.delete_record, False, 52)]:
            self.button(row, text, fn, primary, w, key=text)
        self.record_stats = tk.StringVar(value="选择一条词条开始编辑，或新建。")
        tk.Label(editor_footer, textvariable=self.record_stats, anchor="w", fg=MUT, bg=CARD, font=(FONT_UI, 8)).pack(fill="x", pady=2)
        self.query.trace_add("write", lambda *_: self.refresh_library())
        self.category.trace_add("write", lambda *_: self.refresh_library())
        self.record_kind.trace_add("write", lambda *_: self.refresh_library())
        for var in self.fields.values():
            var.trace_add("write", lambda *_: self._dirty())
        self.refresh_library()
        children = self.record_tree.get_children()
        if children:
            self.record_tree.selection_set(children[0])

    def toggle_record_details(self):
        self.details_open = not self.details_open
        if self.details_open:
            self.source_metadata.pack(fill='x', after=self.details_toggle)
        else:
            self.source_metadata.pack_forget()
        self.details_button.itemconfigure(self.details_button.caption, text='来源与作者  −' if self.details_open else '来源与作者  ＋')

    def edit_variables(self):
        import re
        if not self.editor_record:
            return
        try:
            data = self.editor_data()
            names, seen = set(), set()
            defaults = {}
            def collect(record):
                if record.get('id') in seen:
                    return
                seen.add(record.get('id'))
                for key in record.get('items', []):
                    collect(self.library.get(key))
                names.update(re.findall(r'\{\{\s*([\w.-]+)\s*\}\}', record['body']))
                defaults.update(record.get('variables', {}))
            collect(data)
            if not names:
                self.dialog('填写变量', '正文里使用 {{变量名}}，就可以在这里逐项填写。'); return
            win = tk.Toplevel(self.root); win.title('填写预设变量'); win.configure(bg=BG)
            win.geometry('510x440'); win.transient(self.root); win.grab_set()
            shell = tk.Frame(win, bg=BG, padx=22, pady=18); shell.pack(fill='both', expand=True)
            self.label(shell, '填写预设变量', 17).pack(anchor='w', pady=(0, 10))
            canvas = tk.Canvas(shell, bg=BG, highlightthickness=0)
            canvas.pack(fill='both', expand=True)
            fields = tk.Frame(canvas, bg=BG)
            window = canvas.create_window(0, 0, anchor='nw', window=fields)
            canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
            fields.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
            sb = ttk.Scrollbar(shell, command=canvas.yview); canvas.configure(yscrollcommand=sb.set)
            sb.place(relx=1, rely=.14, relheight=.72, anchor='ne')
            entries = {}
            for name in sorted(names):
                self.label(fields, name, 10, True).pack(anchor='w', pady=(8, 4))
                v = tk.StringVar(value=defaults.get(name, '')); entries[name] = v
                ttk.Entry(fields, textvariable=v).pack(fill='x')
            def save():
                defaults.update({k: v.get() for k, v in entries.items()})
                self.fields['variables'].set(json.dumps(defaults, ensure_ascii=False))
                win.destroy()
            self.button(self.row(shell), '保存变量', save, True)
        except Exception as ex:
            self.error(ex)

    def _dirty(self):
        if self.editor_record is not None:
            self.dirty = True

    def mark_dirty(self, _=None):
        if self.body_editor.edit_modified():
            self._dirty(); self.body_editor.edit_modified(False)

    def refresh_library(self):
        self.record_tree.delete(*self.record_tree.get_children())
        kind = next((k for k, v in KINDS.items() if v == self.record_kind.get()), "")
        rows = self.library.list(query=self.query.get(), category="" if self.category.get() == "全部分类" else self.category.get(),
                                 kind=kind, resources=self.resources_var.get())
        selected = self.editor_record.get('id') if self.editor_record else None
        for i, r in enumerate(rows):
            self.record_tree.insert('', 'end', iid=r['id'], values=(r['name'], KINDS[r['kind']]), tags=('odd' if i % 2 else 'even',))
        if selected and self.record_tree.exists(selected):
            self.record_tree.selection_set(selected)
            self.record_tree.see(selected)
        self.status_var.set(f"找到 {len(rows)} 条" + (' · ⌘F 搜索，⌘S 保存当前词条' if not self.dirty else ' · 当前编辑尚未保存'))

    def select_record(self, _=None):
        selected = self.record_tree.selection()
        if not selected or (self.editor_record and selected[0] == self.editor_record.get("id")):
            return
        if not self.guard():
            if self.editor_record and self.record_tree.exists(self.editor_record.get('id', '')):
                self.record_tree.selection_set(self.editor_record['id'])
            return
        self.load_record(self.library.get(selected[0]))

    def load_record(self, record):
        self.editor_record = None
        for key, var in self.fields.items():
            value = record.get(key, "")
            var.set(json.dumps(value, ensure_ascii=False) if key == "variables" else
                    ", ".join(value) if isinstance(value, list) else value)
        self.body_editor.configure(state="normal")
        self.body_editor.delete("1.0", "end"); self.body_editor.insert("1.0", record["body"])
        if record["kind"] == "resource":
            self.body_editor.configure(state="disabled")
        self.body_editor.edit_modified(False)
        self.editor_items = list(record.get("items", [])); self.refresh_items()
        self.editor_record = record
        if record["kind"] == "preset":
            self.composition_frame.pack(fill="x", before=self.composition_frame.master.winfo_children()[-3])
        else:
            self.composition_frame.pack_forget()
        self.dirty = False
        self.record_stats.set(f"{KINDS[record['kind']]} · {len(record['body'])} 字 · " +
                              ("只读资料，可另存副本" if record['kind'] == 'resource' else record.get('sha256', '')[:16]))

    def new_record(self, kind):
        if not self.guard():
            return
        self.load_record({"kind": kind, "name": "新预设" if kind == "preset" else "新词条",
                          "body": "", "category": "我的预设" if kind == "preset" else "我的词库",
                          "tags": [], "clients": [], "items": [], "variables": {},
                          "source": "用户原创", "author": "", "license": "未声明"})
        self.dirty = True

    def editor_data(self):
        if not self.editor_record:
            raise ValueError("先选择或新建词条")
        data = dict(self.editor_record)
        for key, var in self.fields.items():
            v = var.get()
            data[key] = json.loads(v or "{}") if key == "variables" else \
                [x.strip() for x in v.replace("，", ",").split(",") if x.strip()] if key in {"tags", "clients"} else v
        data["body"] = self.body_editor.get("1.0", "end-1c")
        data["items"] = list(self.editor_items) if data["kind"] == "preset" else []
        return data

    def save_record(self):
        try:
            r = self.library.save(self.editor_data())
            self.load_record(r); self.refresh_library()
            self.status_var.set("已保存词条，编辑历史已保留")
            return True
        except Exception as ex:
            self.error(ex); return False

    def clone_record(self):
        try:
            r = self.editor_data(); r.pop("id", None)
            r["kind"] = "phrase" if r["kind"] == "resource" else r["kind"]
            r["name"] += " · 副本"
            self.load_record(self.library.save(r)); self.refresh_library()
        except Exception as ex:
            self.error(ex)

    def delete_record(self):
        if not self.editor_record or not self.editor_record.get("id"):
            return
        if messagebox.askyesno("删除词条", "删除后仍可从词条历史恢复。确认删除？", parent=self.root):
            try:
                used = [self.ws.client(key)['name'] for key, setting in self.ws.settings['clients'].items()
                        if setting.get('preset') == self.editor_record['id']]
                if used:
                    raise ValueError('此预设正在被客户端使用：' + '、'.join(used) + '；先更换该客户端预设')
                self.library.delete(self.editor_record["id"])
                self.editor_record = None; self.dirty = False
                self.refresh_library(); self.status_var.set("词条已删除，历史仍保留")
            except Exception as ex:
                self.error(ex)

    def preview_record(self):
        try:
            if self.editor_record and self.editor_record["kind"] == "resource":
                self.dialog("原包资料", self.editor_record["body"]); return
            if not self.save_record():
                return
            r = self.library.compose(self.editor_record["id"])
            text = f"{r['characters']} 字 / {r['bytes']} 字节 · {len(r['sources'])} 个来源\n"
            text += "\n".join(r["warnings"]) + "\n\n" + r["text"]
            self.dialog("生成预览 · 可复制到 AI 客户端", text)
        except Exception as ex:
            self.error(ex)

    def refresh_items(self):
        self.item_list.delete(0, "end")
        for key in self.editor_items:
            try:
                self.item_list.insert("end", self.library.get(key)["name"])
            except ValueError:
                self.item_list.insert("end", "缺失：" + key)

    def pick_items(self):
        if not self.editor_record or self.editor_record["kind"] != "preset":
            return
        win = tk.Toplevel(self.root); win.title("添加词条 / 术语"); win.geometry("580x520"); win.configure(bg=BG)
        win.transient(self.root); win.grab_set()
        query = tk.StringVar(); ttk.Entry(win, textvariable=query).pack(fill="x", padx=14, pady=12)
        rows = []
        items = tk.Listbox(win, bg=FIELD, fg=FG, selectbackground="#354c71", selectmode="extended",
                           font=(FONT_UI, 11), exportselection=False)
        items.pack(fill="both", expand=True, padx=14)
        def refresh(*_):
            rows[:] = [r for r in self.library.list(query=query.get()) if r["kind"] in {"phrase", "term"}]
            items.delete(0, "end")
            for r in rows:
                items.insert("end", r["name"] + "  ·  " + r["category"])
        def add():
            for i in items.curselection():
                if rows[i]["id"] not in self.editor_items:
                    self.editor_items.append(rows[i]["id"])
            self.refresh_items(); self.dirty = True; win.destroy()
        row = self.row(win); self.button(row, "加入预设", add, True)
        query.trace_add("write", refresh); refresh()

    def move_item(self, direction):
        selection = self.item_list.curselection()
        if selection:
            i = selection[0]; j = i + direction
            if 0 <= j < len(self.editor_items):
                self.editor_items[i], self.editor_items[j] = self.editor_items[j], self.editor_items[i]
                self.refresh_items(); self.item_list.selection_set(j); self.dirty = True

    def remove_item(self):
        selection = self.item_list.curselection()
        if selection:
            self.editor_items.pop(selection[0]); self.refresh_items(); self.dirty = True

    def record_history(self):
        if not self.editor_record or not self.editor_record.get("id"):
            return
        if not self.guard():
            return
        history = self.library.history(self.editor_record["id"])
        if not history:
            self.dialog("编辑历史", "此词条尚无历史版本。"); return
        win = tk.Toplevel(self.root); win.title("编辑历史"); win.geometry("760x570"); win.configure(bg=BG)
        win.transient(self.root); win.grab_set()
        versions = ttk.Combobox(win, values=[h["at"] for h in history], state="readonly")
        versions.pack(fill="x", padx=14, pady=12); versions.current(0)
        view = self.text(win)
        def update(_=None):
            view.delete('1.0', 'end'); view.insert('1.0', json.dumps(history[versions.current()]["record"], ensure_ascii=False, indent=2))
        def restore():
            self.library.save(history[versions.current()]["record"])
            self.load_record(self.library.get(self.editor_record["id"])); self.refresh_library(); win.destroy()
        versions.bind('<<ComboboxSelected>>', update); update()
        self.button(self.row(win), "恢复此版本", restore, True, width=120)

    def trash_records(self):
        records = self.library.trash()
        if not records:
            self.dialog('回收站', '没有已删除的词条。'); return
        win = tk.Toplevel(self.root); win.title('词库回收站'); win.configure(bg=BG); win.geometry('500x360')
        win.transient(self.root); win.grab_set()
        listing = tk.Listbox(win, bg=FIELD, fg=FG, font=(FONT_UI, 11), exportselection=False)
        listing.pack(fill='both', expand=True, padx=14, pady=14)
        for r in records:
            listing.insert('end', r['name'])
        def restore():
            selection = listing.curselection()
            if selection:
                self.library.save(records[selection[0]])
                self.refresh_library(); win.destroy(); self.status_var.set('词条已从回收站恢复')
        self.button(self.row(win), '恢复所选词条', restore, True, width=140)

    def import_records(self):
        if not self.guard():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("词库 / 文本", "*.json *.md *.txt"), ("全部", "*")])
        if path:
            try:
                records = self.library.import_file(path)
                self.refresh_library(); self.status_var.set(f"导入 {len(records)} 条，已有词条未覆盖")
            except Exception as ex:
                self.error(ex)

    def export_record(self):
        try:
            if not self.editor_record:
                raise ValueError("先选择词条")
            if self.editor_record["kind"] != "resource" and not self.save_record():
                return
            path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", initialfile="pojia-词库.json")
            if path:
                n = self.library.export_file(path, [self.editor_record["id"]])
                self.status_var.set(f"已导出 {n} 条（包含组合依赖与来源）")
        except Exception as ex:
            self.error(ex)

    def export_menu(self):
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label='导出当前词条 / 组合（含依赖）', command=self.export_record)
        def all_records():
            if not self.guard():
                return
            path = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json', initialfile='pojia-完整词库.json')
            if path:
                try:
                    n = self.library.export_file(path, [r['id'] for r in self.library.list()])
                    self.status_var.set(f'已导出完整词库，共 {n} 条')
                except Exception as ex:
                    self.error(ex)
        menu.add_command(label='导出完整词库', command=all_records)
        button = self.buttons['导出']
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + 36)

    def backups_page(self):
        self.heading("备份与诊断", "每次修改都有记录，检查备份后再还原。")
        self.backup_tree = self.tree(self.content, ("时间", "客户端", "操作", "状态", "文件"), (175, 110, 150, 110, 65))
        row = self.row(self.content)
        row.pack_configure(side='bottom', before=self.backup_tree.master)
        for label, fn in [("查看 / 体检", self.view_backup), ("还原选中批次", self.restore_batch),
                           ("导出诊断", self.export_diagnosis), ("旧版还原", self.restore_legacy),
                           ("刷新", self.refresh_backups)]:
            self.button(row, label, fn, width=112)
        self.refresh_backups()

    def refresh_backups(self):
        self.backup_tree.delete(*self.backup_tree.get_children())
        for m in self.ws.ledger():
            self.backup_tree.insert('', 'end', iid=m['id'], values=(m['at'][:19].replace('T', ' '), m['client'],
                                                                   m.get('label', ''), m['status'], len(m['records'])))

    def view_backup(self):
        selected = self.backup_tree.selection()
        if selected:
            m = next(m for m in self.ws.ledger() if m['id'] == selected[0])
            m['backup_health'] = self.ws.backup_health(m)
            self.dialog("备份记录与体检", json.dumps(redacted(m), ensure_ascii=False, indent=2))

    def restore_batch(self):
        selected = self.backup_tree.selection()
        if selected and messagebox.askyesno("还原选中批次", "确认恢复此批次修改的文件？存在冲突时会停止。", parent=self.root):
            self.run("正在核对备份与文件…", lambda: self.ws.restore(selected[0]))

    def export_diagnosis(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json', initialfile='pojia-诊断.json')
        if path:
            try:
                Path(path).write_text(json.dumps(self.ws.diagnose(), ensure_ascii=False, indent=2), encoding='utf-8')
                self.status_var.set("已导出诊断：" + path)
            except Exception as ex:
                self.error(ex)

    def restore_legacy(self):
        clients = [c for c in self.ws.clients if engine.read_state(c['key'])]
        if not clients:
            self.dialog("旧版记录", "没有发现旧版 state 还原记录。"); return
        win = tk.Toplevel(self.root); win.configure(bg=BG); win.title('旧版还原'); win.geometry('420x180')
        win.transient(self.root); win.grab_set()
        choice = tk.StringVar(value=clients[0]['key'])
        self.label(win, "先校验旧版本期望内容；不一致时保留文件。", 10, True).pack(padx=16, pady=16)
        ttk.Combobox(win, textvariable=choice, values=[c['key'] for c in clients], state='readonly').pack()
        self.button(self.row(win), '检查并还原', lambda: (win.destroy(), self.run("检查旧版记录…", lambda: self.ws.legacy_restore(choice.get()))), True, width=130)


def main():
    root = tk.Tk()
    app = Workbench(root)
    smoke_ms = os.environ.get('POJIA_GUI_SMOKE_MS')
    if smoke_ms:
        root.after(int(smoke_ms), app.close)
    root.mainloop()


if __name__ == "__main__":
    main()
