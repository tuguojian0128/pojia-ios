"""Native offline workspace: vocabulary, presets, clients, extensions and backups."""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

import pojia_engine as engine
from pojia_ui import capsule, FONT_UI, TK_SCALING
from pojia_workspace import Workspace, SKILL_DIRS, MCP_FILES, redacted

BG, CARD, FIELD = "#0b1019", "#172031", "#111925"
FG, MUT, BLUE, BORDER = "#e8edf6", "#94a4bc", "#a6b8df", "#2b384b"
KINDS = {"phrase": "词条", "term": "术语", "preset": "组合预设", "resource": "原包资料"}


class Pill(tk.Canvas):
    def __init__(self, parent, text, command, primary=False, width=108):
        super().__init__(parent, width=width, height=36, highlightthickness=0, bg=parent.cget("bg"))
        self.command, self.primary, self.label = command, primary, text
        self.normal = BLUE if primary else "#253146"
        self.shape = capsule(self, 1, 2, width - 1, 34, fill=self.normal, outline=BORDER)
        self.create_text(width / 2, 18, text=text, fill="#142135" if primary else FG,
                         font=(FONT_UI, 10))
        self.bind("<Enter>", lambda _: self.itemconfigure(self.shape, fill="#bdccee" if primary else "#354760"))
        self.bind("<Leave>", lambda _: self.itemconfigure(self.shape, fill=self.normal))
        self.bind("<Button-1>", lambda _: command())
        self.bind("<Return>", lambda _: command())
        self.configure(takefocus=True, cursor="hand2")


class Workbench:
    def __init__(self, root, workspace=None):
        self.root = root
        self.ws = workspace or Workspace(engine)
        self.library = self.ws.library
        self.busy, self.page = False, ""
        self.results = queue.Queue()
        self.editor_record, self.editor_items = None, []
        self.dirty = False
        self.mcp_dirty = False
        self.buttons, self.nav = {}, {}
        root.title(f"{engine.APP_NAME} v{engine.APP_VER} · 词库工作台")
        width, height = min(1120, root.winfo_screenwidth() - 40), min(820, root.winfo_screenheight() - 95)
        root.geometry(f"{width}x{height}")
        root.minsize(880, 620)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.tk.call("tk", "scaling", TK_SCALING)
        self._style()
        self._layout()
        self.show("clients")
        self._poll_id = root.after(80, self._poll)

    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=FG, font=(FONT_UI, 10))
        s.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG, bordercolor=BORDER, padding=6)
        s.configure("TCombobox", fieldbackground=FIELD, foreground=FG, background=CARD, padding=5,
                    arrowcolor=MUT, selectbackground=FIELD, selectforeground=FG)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)])
        s.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG,
                    rowheight=35, borderwidth=0, font=(FONT_UI, 10))
        s.configure("Treeview.Heading", background=CARD, foreground=MUT, font=(FONT_UI, 9), padding=7)
        s.map("Treeview", background=[("selected", "#304466")], foreground=[("selected", "#ffffff")])
        s.configure("TCheckbutton", background=BG, foreground=MUT)
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)

    def label(self, parent, text, size=10, muted=False):
        return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=MUT if muted else FG,
                        font=(FONT_UI, size), anchor="w", justify="left")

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
                    wrap="word", bd=0, padx=12, pady=10, font=(FONT_UI, 10), height=height,
                    undo=True, highlightthickness=1, highlightbackground=BORDER)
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
        for col, w in zip(columns, widths):
            t.heading(col, text=col); t.column(col, width=w, minwidth=65, stretch=True)
        sb = ttk.Scrollbar(f, command=t.yview); t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); t.pack(fill="both", expand=True)
        return t

    def _layout(self):
        header = tk.Frame(self.root, bg=BG, padx=22, pady=16); header.pack(fill="x")
        brand = tk.Frame(header, bg=BG); brand.pack(side="left")
        self.label(brand, engine.APP_NAME, 19).pack(anchor="w")
        self.label(brand, "本地词库 · 组合预设 · 客户端配置", 9, True).pack(anchor="w", pady=(3, 0))
        actions = tk.Frame(header, bg=BG); actions.pack(side="right")
        for label, fn, primary in [("全部破甲", self.apply_all, True), ("全部还原", self.restore_all, False),
                                   ("全部检测", self.detect_all, False)]:
            self.button(actions, label, fn, primary, key=label)
        body = tk.Frame(self.root, bg=BG); body.pack(fill="both", expand=True)
        sidebar = tk.Frame(body, bg=BG, width=156, padx=14); sidebar.pack(side="left", fill="y"); sidebar.pack_propagate(False)
        for key, label in [("clients", "客户端"), ("library", "词库"), ("presets", "组合预设"),
                           ("extensions", "技能 / MCP"), ("backups", "备份 / 诊断")]:
            button = Pill(sidebar, label, lambda k=key: self.show(k), width=132)
            button.pack(pady=5); self.nav[key] = button
        self.label(sidebar, "v" + engine.APP_VER, 9, True).pack(side="bottom", anchor="w", pady=16)
        self.content = tk.Frame(body, bg=BG, padx=8, pady=3); self.content.pack(fill="both", expand=True, padx=(0, 16))
        self.status_var = tk.StringVar(value="先选词条组成预设，预览后应用到客户端。")
        status = tk.Label(self.root, textvariable=self.status_var, anchor="w", bg=CARD, fg=MUT,
                          font=(FONT_UI, 9), padx=18, pady=9)
        status.pack(fill="x", side="bottom")
        self.root.bind('<MouseWheel>', self.scroll_editor, add='+')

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
            self.root.destroy()

    def show(self, page):
        if not self.guard():
            return
        self.page = page
        self.editor_record = None
        for child in self.content.winfo_children():
            child.destroy()
        for key, button in self.nav.items():
            button.itemconfigure(button.shape, fill="#394e70" if key == page else button.normal)
        {"clients": self.clients_page, "library": self.library_page, "presets": self.library_page,
         "extensions": self.extensions_page, "backups": self.backups_page}[page]()

    def error(self, error):
        self.status_var.set(str(error)[:180])
        messagebox.showerror("操作未完成", str(error), parent=self.root)

    def run(self, message, fn):
        if self.busy:
            self.status_var.set("当前操作处理中，请稍候")
            return
        self.busy = True; self.status_var.set(message)
        def worker():
            try:
                self.results.put((True, fn()))
            except Exception as ex:
                self.results.put((False, str(ex)))
        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                ok, result = self.results.get_nowait()
                self.busy = False
                if ok:
                    self.status_var.set(result.get("message", str(result)) if isinstance(result, dict) else str(result))
                    if self.page == "clients":
                        self.refresh_clients()
                    if self.page == "backups":
                        self.refresh_backups()
                else:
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
        self.label(self.content, "客户端管理", 17).pack(anchor="w")
        self.label(self.content, "选择预设 → 保存配置 → 预览差异 → 写入。新客户端适配已通过夹具验证。", 9, True).pack(anchor="w", pady=6)
        self.client_tree = self.tree(self.content, ("客户端", "目录", "预设", "状态"), (140, 270, 145, 150), height=9)
        self.client_tree.bind("<<TreeviewSelect>>", self.load_client)
        self.client_tree.configure(show="tree headings")
        self.client_tree.column('#0', width=40, minwidth=40, stretch=False)
        self.client_tree.heading('#0', text='')
        self.client_logos = {}
        for c in self.ws.clients:
            path = engine.RES / 'assets' / 'logos' / (c.get('logo', c['key']) + '.png')
            if path.is_file():
                try:
                    logo = tk.PhotoImage(file=str(path))
                    self.client_logos[c['key']] = logo.subsample(max(1, round(logo.width() / 28)))
                except tk.TclError:
                    pass
        config = tk.Frame(self.content, bg=BG); config.pack(fill="x", pady=9)
        row = self.row(config)
        self.label(row, "配置目录", muted=True).pack(side="left", padx=(0, 10))
        self.client_path = tk.StringVar()
        ttk.Entry(row, textvariable=self.client_path).pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.button(row, "选择目录", self.choose_root, width=90)
        self.button(row, "自动路径", lambda: self.client_path.set(""), width=90)
        row = self.row(config)
        self.label(row, "当前预设", muted=True).pack(side="left", padx=(0, 10))
        self.client_preset = tk.StringVar()
        self.preset_choices = {"原包规则": "", **{r["name"] + " · " + r["id"][:12]: r["id"] for r in self.library.list(kind="preset")}}
        ttk.Combobox(row, textvariable=self.client_preset, values=list(self.preset_choices), state="readonly").pack(side="left", fill="x", expand=True)
        self.label(row, "变量 JSON", muted=True).pack(side="left", padx=9)
        self.client_variables = tk.StringVar(value="{}")
        ttk.Entry(row, textvariable=self.client_variables, width=30).pack(side="left")
        row = self.row(config)
        self.button(row, "保存配置", self.save_client, key="保存客户端")
        self.button(row, "预览并应用", self.apply_selected, True, width=120, key="应用客户端")
        self.button(row, "还原此客户端", self.restore_selected, width=120)
        self.button(row, "详细检测", self.inspect_selected)
        self.button(row, "核实加载", self.loading_evidence, width=90)
        self.refresh_clients()
        self.client_tree.selection_set(self.ws.clients[0]["key"])

    def refresh_clients(self):
        selected = self.client_tree.selection()
        self.client_tree.delete(*self.client_tree.get_children())
        for c in self.ws.clients:
            info = self.ws.inspect(c["key"])
            try:
                preset = self.library.get(info["preset"])["name"] if info["preset"] else "原包规则"
            except ValueError:
                preset = '预设缺失，请重新选择'
            state = "已写入 · 加载待核实" if info["written"] else '预设已变化 / 文件有差异' if info['needs_apply'] else "原包规则已存在" if info["legacy"] else "待配置" if info["detected"] else "未检测到目录"
            self.client_tree.insert("", "end", iid=c["key"], image=self.client_logos.get(c['key'], ''),
                                    values=(c["name"], str(self.ws.root(c["key"])), preset, state))
        if selected:
            self.client_tree.selection_set(selected)

    def load_client(self, _=None):
        try:
            key = self.selected_client()
            setting = self.ws.settings["clients"].get(key, {})
            self.client_path.set(setting.get("root", ""))
            choice = next((n for n, k in self.preset_choices.items() if k == setting.get("preset", "")), "原包规则")
            self.client_preset.set(choice)
            self.client_variables.set(json.dumps(setting.get("variables", {}), ensure_ascii=False))
        except ValueError:
            pass

    def choose_root(self):
        path = filedialog.askdirectory(parent=self.root, title="选择客户端配置目录")
        if path:
            self.client_path.set(path)

    def save_client(self):
        try:
            key = self.selected_client()
            self.ws.configure(key, root=self.client_path.get(), preset=self.preset_choices[self.client_preset.get()],
                              variables=json.loads(self.client_variables.get()))
            self.refresh_clients(); self.status_var.set("配置已保存；点击预览并应用可检查实际修改")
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
        try:
            key = self.selected_client()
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
                self.dialog("全部检测 · 文件状态与加载状态分开", json.dumps(self.ws.diagnose(), ensure_ascii=False, indent=2))
            except Exception as ex:
                self.error(ex)

    def library_page(self):
        self.label(self.content, "组合预设" if self.page == "presets" else "词库", 17).pack(anchor="w")
        self.label(self.content, "词条可组合、术语可复用；原包资料可搜索与另存。{{变量名}} 在生成时填写。", 9, True).pack(anchor="w", pady=6)
        tools = self.row(self.content)
        self.query = tk.StringVar(); self.category = tk.StringVar(value="全部分类")
        self.record_kind = tk.StringVar(value="组合预设" if self.page == "presets" else "全部类型")
        self.resources_var = tk.BooleanVar(value=False)
        ttk.Entry(tools, textvariable=self.query, width=24).pack(side="left", fill="x", expand=True, padx=(0, 6))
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
        left = tk.Frame(panes, bg=BG); right_shell = tk.Frame(panes, bg=BG)
        panes.add(left, minsize=220, width=260); panes.add(right_shell, minsize=390)
        self.editor_canvas = tk.Canvas(right_shell, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(right_shell, command=self.editor_canvas.yview)
        self.editor_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y'); self.editor_canvas.pack(fill='both', expand=True)
        right = tk.Frame(self.editor_canvas, bg=BG)
        window = self.editor_canvas.create_window(0, 0, anchor='nw', window=right)
        right.bind('<Configure>', lambda _: self.editor_canvas.configure(scrollregion=self.editor_canvas.bbox('all')))
        self.editor_canvas.bind('<Configure>', lambda e: self.editor_canvas.itemconfigure(window, width=e.width))
        self.record_tree = self.tree(left, ("名称", "类型"), (170, 75))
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
        metadata = self.row(right)
        for key, label in [("source", "来源"), ("license", "许可"), ("author", "作者")]:
            self.label(metadata, label, muted=True).pack(side="left", padx=(0, 4))
            v = tk.StringVar(); self.fields[key] = v
            ttk.Entry(metadata, textvariable=v, width=10).pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.body_editor = self.text(right, height=7)
        self.body_editor.bind("<<Modified>>", self.mark_dirty)
        self.composition_frame = tk.Frame(right, bg=BG)
        self.composition_frame.pack(fill="x")
        self.label(self.composition_frame, "组合顺序 · 先按此顺序合并，再追加上方正文", 9, True).pack(anchor="w")
        compose_row = self.row(self.composition_frame)
        self.item_list = tk.Listbox(compose_row, height=3, bg=FIELD, fg=FG, selectbackground="#354c71",
                                   bd=0, font=(FONT_UI, 9), exportselection=False)
        self.item_list.pack(side="left", fill="x", expand=True)
        controls = tk.Frame(compose_row, bg=BG); controls.pack(side="right")
        self.button(controls, "添加", self.pick_items, width=60)
        self.button(controls, "↑", lambda: self.move_item(-1), width=36)
        self.button(controls, "↓", lambda: self.move_item(1), width=36)
        self.button(controls, "移除", self.remove_item, width=60)
        row = self.row(right)
        self.label(row, "变量 JSON", muted=True).pack(side="left", padx=(0, 7))
        self.fields["variables"] = tk.StringVar(value="{}")
        ttk.Entry(row, textvariable=self.fields["variables"]).pack(fill="x", expand=True)
        row = self.row(right)
        for text, fn, primary, w in [("保存", self.save_record, True, 56), ("另存副本", self.clone_record, False, 76),
                                     ("生成预览", self.preview_record, False, 76), ("编辑历史", self.record_history, False, 76),
                                     ("删除", self.delete_record, False, 52)]:
            self.button(row, text, fn, primary, w, key=text)
        self.record_stats = tk.StringVar(value="选择一条词条开始编辑，或新建。")
        tk.Label(right, textvariable=self.record_stats, anchor="w", fg=MUT, bg=BG, font=(FONT_UI, 8)).pack(fill="x", pady=2)
        self.query.trace_add("write", lambda *_: self.refresh_library())
        self.category.trace_add("write", lambda *_: self.refresh_library())
        self.record_kind.trace_add("write", lambda *_: self.refresh_library())
        for var in self.fields.values():
            var.trace_add("write", lambda *_: self._dirty())
        self.refresh_library()
        children = self.record_tree.get_children()
        if children:
            self.record_tree.selection_set(children[0])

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
        for r in rows:
            self.record_tree.insert("", "end", iid=r["id"], values=(r["name"], KINDS[r["kind"]]))
        self.status_var.set(f"找到 {len(rows)} 条 · 支持名称、正文与标签联合搜索")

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

    def extensions_page(self):
        self.label(self.content, "技能与 MCP", 17).pack(anchor="w")
        self.label(self.content, "技能仅复制文件；MCP 仅合并配置。预览后写入，操作会记录到备份批次。", 9, True).pack(anchor="w", pady=7)
        row = self.row(self.content)
        self.extension_target = tk.StringVar(value="claude")
        self.label(row, "目标客户端", muted=True).pack(side="left", padx=(0, 9))
        ttk.Combobox(row, textvariable=self.extension_target, values=[c["key"] for c in self.ws.clients], state="readonly").pack(side="left")
        self.button(row, "导入技能目录", self.import_skill, width=130)
        self.button(row, "预览同步技能", self.sync_skill, True, width=130)
        self.skills_data = self.ws.skills()
        self.skill_tree = self.tree(self.content, ("技能", "来源", "位置"), (150, 100, 360), height=6)
        for i, s in enumerate(self.skills_data):
            self.skill_tree.insert("", "end", iid=str(i), values=(s["name"], s["source"], s["path"]))
        self.skill_tree.bind("<Double-1>", lambda _: self.view_skill())
        self.label(self.content, "MCP 配置 JSON · 支持 claude / gemini / qwen / cursor", 11).pack(anchor="w", pady=(12, 3))
        self.mcp_text = self.text(self.content, height=5)
        draft = self.ws.home / 'mcp-draft.json'
        self.mcp_text.insert('1.0', draft.read_text(encoding='utf-8') if draft.is_file() else '{\n  "mcpServers": {}\n}')
        self.mcp_text.edit_modified(False)
        def edited(_=None):
            if self.mcp_text.edit_modified():
                self.mcp_dirty = True
                self.mcp_text.edit_modified(False)
        self.mcp_text.bind('<<Modified>>', edited)
        self.mcp_dirty = False
        row = self.row(self.content)
        self.button(row, "读取当前配置", self.read_mcp, width=130)
        self.button(row, "导入 JSON", self.import_mcp)
        self.button(row, "保存草稿", self.save_mcp_draft)
        self.button(row, "预览合并 MCP", self.sync_mcp, True, width=130)

    def save_mcp_draft(self):
        try:
            from pojia_workspace import atomic
            text = self.mcp_text.get('1.0', 'end-1c')
            json.loads(text)
            atomic(self.ws.home / 'mcp-draft.json', text.encode('utf-8'))
            self.mcp_dirty = False
            self.status_var.set('MCP 草稿已保存到本机数据目录')
            return True
        except Exception as ex:
            self.error(ex); return False

    def view_skill(self):
        selected = self.skill_tree.selection()
        if selected:
            skill = self.skills_data[int(selected[0])]
            self.dialog(skill['name'], skill['source'] + '\n\n' + skill['body'])

    def import_skill(self):
        path = filedialog.askdirectory(parent=self.root, title="选择包含 SKILL.md 的目录")
        if path:
            try:
                self.ws.import_skill(path); self.show("extensions")
            except Exception as ex:
                self.error(ex)

    def sync_skill(self):
        try:
            selected = self.skill_tree.selection()
            if not selected:
                raise ValueError("先选择技能，可双击查看内容")
            skill = self.skills_data[int(selected[0])]
            self.confirm_changes(self.ws.skill_plan(self.extension_target.get(), skill), "技能同步 · " + skill['name'], 'skill')
        except Exception as ex:
            self.error(ex)

    def mcp_path(self):
        key = self.extension_target.get()
        if key not in MCP_FILES:
            raise ValueError("此客户端尚未适配 MCP JSON")
        return (self.ws.root(key).parent if key == 'claude' else self.ws.root(key)) / MCP_FILES[key]

    def read_mcp(self):
        try:
            path = self.mcp_path()
            obj = json.loads(path.read_text()) if path.is_file() else {"mcpServers": {}}
            # Keep secrets out of this convenience read; merging still preserves the real values.
            obj = redacted({"mcpServers": obj.get("mcpServers", {})})
            self.mcp_text.delete('1.0', 'end'); self.mcp_text.insert('1.0', json.dumps(obj, ensure_ascii=False, indent=2))
            self.status_var.set("当前 MCP 已脱敏显示；请勿把 [已隐藏] 占位符直接同步回去")
        except Exception as ex:
            self.error(ex)

    def import_mcp(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("JSON", "*.json")])
        if path:
            try:
                text = Path(path).read_text(encoding='utf-8-sig'); json.loads(text)
                self.mcp_text.delete('1.0', 'end'); self.mcp_text.insert('1.0', text)
            except Exception as ex:
                self.error(ex)

    def sync_mcp(self):
        try:
            text = self.mcp_text.get('1.0', 'end-1c')
            if "[已隐藏]" in text:
                raise ValueError("配置含脱敏占位符，请仅提交实际需要新增或修改的服务")
            self.confirm_changes(self.ws.mcp_plan(self.extension_target.get(), text), "MCP 配置合并", 'mcp')
        except Exception as ex:
            self.error(ex)

    def backups_page(self):
        self.label(self.content, "备份与诊断", 17).pack(anchor="w")
        self.label(self.content, "每次写入记录前后哈希。还原时检测后续编辑和备份损坏，冲突文件保留。", 9, True).pack(anchor="w", pady=7)
        self.backup_tree = self.tree(self.content, ("时间", "客户端", "操作", "状态", "文件"), (175, 110, 150, 110, 65))
        row = self.row(self.content)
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
    Workbench(root)
    root.mainloop()


if __name__ == "__main__":
    main()
