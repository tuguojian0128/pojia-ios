"""Shared native controls and a restrained dark palette for the workbench."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from pojia_ui import capsule, rr, FONT_UI

BG, SIDEBAR, CARD, FIELD = '#191c23', '#13161c', '#22262f', '#1c2028'
FG, MUT, BLUE, BORDER = '#edf0f6', '#a0a9ba', '#b8c8ef', '#343b49'
GREEN, AMBER = '#80c9ac', '#e0bc83'
ROW_ALT, SELECT, HOVER = '#20252e', '#303c51', '#2d3543'


def line_icon(canvas, name, x, y, color=MUT):
    """Small navigation marks drawn consistently at 16 × 16."""
    def line(*points):
        return canvas.create_line(*[v + (x if i % 2 == 0 else y) for i, v in enumerate(points)],
                                  fill=color, width=1.5, capstyle='round', joinstyle='round', tags='icon')
    def rect(a, b, c, d):
        canvas.create_rectangle(x+a, y+b, x+c, y+d, outline=color, width=1.4, tags='icon')
    if name == 'clients':
        rect(1, 1, 15, 11); line(5, 15, 11, 15); line(8, 11, 8, 15)
    elif name == 'library':
        rect(2, 1, 14, 15); line(6, 1, 6, 15); line(9, 5, 12, 5); line(9, 9, 12, 9)
    elif name == 'presets':
        line(1, 5, 8, 1, 15, 5, 8, 9, 1, 5); line(1, 9, 8, 13, 15, 9); line(1, 13, 8, 17, 15, 13)
    elif name == 'extensions':
        rect(1, 1, 6, 6); rect(10, 1, 15, 6); rect(1, 10, 6, 15)
        line(10, 12.5, 15, 12.5); line(12.5, 10, 12.5, 15)
    elif name == 'backups':
        canvas.create_arc(x+1, y+1, x+15, y+15, start=35, extent=290,
                          style='arc', outline=color, width=1.5, tags='icon')
        line(1, 1, 1, 6, 6, 6); line(8, 4, 8, 8, 11, 10)


class SearchField(tk.Frame):
    def __init__(self, parent, variable, placeholder='搜索', width=24):
        super().__init__(parent, bg=FIELD, highlightbackground=BORDER, highlightthickness=1)
        icon = tk.Canvas(self, width=30, height=30, bg=FIELD, highlightthickness=0)
        icon.create_oval(10, 8, 20, 18, outline=MUT, width=1.5)
        icon.create_line(18, 17, 23, 22, fill=MUT, width=1.5, capstyle='round')
        icon.pack(side='left')
        self.entry = ttk.Entry(self, textvariable=variable, width=width, style='Search.TEntry')
        self.entry.pack(side='left', fill='both', expand=True)
        self.placeholder = tk.Label(self.entry, text=placeholder, bg=FIELD, fg=MUT, font=(FONT_UI, 10), cursor='xterm')
        self.placeholder.bind('<Button-1>', lambda _: self.entry.focus_set())
        self.entry.bind('<FocusIn>', lambda _: self.configure(highlightbackground=BLUE))
        self.entry.bind('<FocusOut>', lambda _: self.configure(highlightbackground=BORDER))
        def update(*_):
            if variable.get():
                self.placeholder.place_forget()
            else:
                self.placeholder.place(x=3, rely=.5, anchor='w')
        trace = variable.trace_add('write', update)
        self.bind('<Destroy>', lambda e: variable.trace_remove('write', trace) if e.widget is self else None)
        update()

    def focus_set(self):
        self.entry.focus_set()

    def selection_range(self, first, last):
        self.entry.selection_range(first, last)


class StatusBadge(tk.Label):
    def __init__(self, parent):
        super().__init__(parent, font=(FONT_UI, 9), padx=10, pady=4, bd=0)
        self.set('未选择', 'muted')

    def set(self, text, tone='muted'):
        background, foreground = {'success': ('#283e38', GREEN), 'warning': ('#40392d', AMBER),
                                  'muted': ('#303744', MUT)}[tone]
        self.configure(text=text, bg=background, fg=foreground)


class Pill(tk.Canvas):
    def __init__(self, parent, text, command, primary=False, width=108):
        super().__init__(parent, width=width, height=38, highlightthickness=0, bg=parent.cget('bg'))
        self.command, self.primary, self.label = command, primary, text
        self.normal = BLUE if primary else '#2a313e'
        self.active = False
        self.enabled = True
        self.shape = capsule(self, 1, 2, width - 1, 36, fill=self.normal, outline='' if primary else BORDER)
        self.caption = self.create_text(width / 2, 19, text=text, fill='#162338' if primary else FG,
                                        font=(FONT_UI, 10))
        self.bind('<Enter>', lambda _: self._paint(True))
        self.bind('<Leave>', lambda _: self._paint())
        self.bind('<Button-1>', self.invoke)
        self.bind('<Return>', self.invoke)
        self.bind('<space>', self.invoke)
        self.bind('<FocusIn>', lambda _: self.itemconfigure(self.shape, outline=BLUE, width=1))
        self.bind('<FocusOut>', lambda _: self._paint())
        self.configure(takefocus=True, cursor='hand2')

    def invoke(self, _=None):
        if self.enabled:
            self.command()

    def _paint(self, hover=False):
        color = SELECT if self.active else '#d0dcf6' if self.primary and hover else HOVER if hover else self.normal
        self.itemconfigure(self.shape, fill=color if self.enabled else '#232833',
                           outline=BLUE if self.active else '' if self.primary else BORDER)
        self.itemconfigure(self.caption, fill=('#1c2840' if self.primary else FG) if self.enabled else '#717e91')

    def set_active(self, value):
        self.active = value
        self._paint()

    def set_enabled(self, value):
        self.enabled = value
        self.configure(cursor='hand2' if value else 'arrow')
        self._paint()


class Navigation(tk.Canvas):
    def __init__(self, parent, text, symbol, command):
        super().__init__(parent, width=166, height=44, bg=SIDEBAR, highlightthickness=0, takefocus=True, cursor='hand2')
        self.active = False
        self.normal = SIDEBAR
        self.shape = rr(self, 1, 1, 165, 43, 10, fill=SIDEBAR, outline='')
        line_icon(self, symbol, 17, 13)
        self.create_text(45, 22, text=text, anchor='w', font=(FONT_UI, 10), fill=MUT, tags='caption')
        self.dot = rr(self, 3, 14, 6, 30, 1.5, fill=BLUE, outline='', state='hidden')
        self.bind('<Button-1>', lambda _: command())
        self.bind('<Return>', lambda _: command())
        self.bind('<space>', lambda _: command())
        self.bind('<Enter>', lambda _: self._paint(True))
        self.bind('<Leave>', lambda _: self._paint())
        self.bind('<FocusIn>', lambda _: self.itemconfigure(self.shape, outline=BORDER))
        self.bind('<FocusOut>', lambda _: self.itemconfigure(self.shape, outline=''))

    def set_active(self, value):
        self.active = value
        self._paint()

    def _paint(self, hover=False):
        self.itemconfigure(self.shape, fill='#283344' if self.active else '#202630' if hover else SIDEBAR)
        self.itemconfigure('caption', fill=FG if self.active else MUT)
        for item in self.find_withtag('icon'):
            self.itemconfigure(item, **({'fill': BLUE if self.active else MUT} if self.type(item) == 'line'
                                        else {'outline': BLUE if self.active else MUT}))
        self.itemconfigure(self.dot, state='normal' if self.active else 'hidden')


class ToggleSwitch(tk.Canvas):
    """Independent client switch. Its position changes only after file verification."""
    def __init__(self, parent, command):
        super().__init__(parent, width=54, height=30, bg=FIELD, highlightthickness=0,
                         takefocus=True, cursor='hand2')
        self.command = command
        self.on, self.pending, self.enabled = False, False, True
        self.track = capsule(self, 2, 4, 52, 26, fill='#3b485c', outline='')
        self.knob = self.create_oval(5, 7, 21, 23, fill='#e6edf7', outline='')
        self.bind('<Button-1>', self.invoke)
        self.bind('<Return>', self.invoke)
        self.bind('<space>', self.invoke)
        self.bind('<FocusIn>', lambda _: self.itemconfigure(self.track, outline=BLUE, width=1))
        self.bind('<FocusOut>', lambda _: self.itemconfigure(self.track, outline=''))

    def invoke(self, _=None):
        if self.enabled and not self.pending:
            self.command()
        return 'break'

    def set_state(self, on, pending=False, enabled=True, background=None):
        self.on, self.pending, self.enabled = bool(on), bool(pending), bool(enabled)
        if background:
            self.configure(bg=background)
        color = '#8b714c' if pending else '#4caa87' if on else '#475367'
        if not enabled and not on:
            color = '#323b49'
        self.itemconfigure(self.track, fill=color)
        self.itemconfigure(self.knob, fill='#f2d29c' if pending else '#ffffff' if enabled or on else '#6a7990')
        x = 33 if on else 5
        self.coords(self.knob, x, 7, x + 16, 23)
        self.configure(cursor='watch' if pending else 'hand2' if enabled else 'arrow')


def apply_style(root):
    s = ttk.Style(root)
    s.theme_use('clam')
    s.configure('.', font=(FONT_UI, 10), background=BG, foreground=FG,
                bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
    s.configure('TFrame', background=BG)
    s.configure('TLabel', background=BG, foreground=FG)
    s.configure('TEntry', fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                borderwidth=1, padding=(10, 7), lightcolor=BORDER, darkcolor=BORDER, bordercolor=BORDER)
    s.map('TEntry', bordercolor=[('focus', BLUE)], lightcolor=[('focus', BLUE)], darkcolor=[('focus', BLUE)])
    s.configure('Search.TEntry', padding=(2, 7), borderwidth=0)
    s.layout('Search.TEntry', [('Entry.padding', {'sticky': 'nswe', 'children': [('Entry.textarea', {'sticky': 'nswe'})]})])
    s.configure('TCombobox', fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=MUT,
                borderwidth=1, padding=(9, 7), arrowsize=12, lightcolor=BORDER, darkcolor=BORDER, bordercolor=BORDER)
    s.map('TCombobox', fieldbackground=[('readonly', FIELD)], foreground=[('readonly', FG)],
          background=[('active', HOVER)], bordercolor=[('focus', BLUE)])
    s.configure('Treeview', background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=44,
                borderwidth=0, relief='flat')
    s.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
    s.configure('Treeview.Heading', background=CARD, foreground=MUT, font=(FONT_UI, 9),
                padding=(10, 9), relief='flat', borderwidth=0)
    s.layout('Treeview.Heading', [('Treeheading.cell', {'sticky': 'nswe'}),
                                ('Treeheading.padding', {'sticky': 'nswe', 'children': [
                                    ('Treeheading.text', {'sticky': 'we'})]})])
    s.map('Treeview.Heading', background=[('active', HOVER)])
    s.map('Treeview', background=[('selected', SELECT)], foreground=[('selected', '#f4f6fb')])
    s.configure('TCheckbutton', background=BG, foreground=MUT, focuscolor=BG,
                indicatorbackground=FIELD, indicatorforeground=BLUE)
    s.map('TCheckbutton', background=[('active', BG)])
    s.configure('Vertical.TScrollbar', background='#394a62', troughcolor=FIELD, borderwidth=0,
                arrowsize=0, width=8, relief='flat')
    s.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
        ('Vertical.Scrollbar.thumb', {'sticky': 'nswe', 'expand': True})]})])
    s.map('Vertical.TScrollbar', background=[('active', '#5b718e'), ('pressed', '#708cb1')])
    root.option_add('*TCombobox*Listbox.background', FIELD)
    root.option_add('*TCombobox*Listbox.foreground', FG)
    root.option_add('*TCombobox*Listbox.selectBackground', '#304665')
    root.option_add('*TCombobox*Listbox.font', (FONT_UI, 10))
    return s


def short_path(path):
    from pathlib import Path
    p = Path(path)
    try:
        rel = p.relative_to(Path.home())
        parts = rel.parts
        return '~/' + ('…/' if len(parts) > 3 else '') + '/'.join(parts[-3:])
    except ValueError:
        return str(p) if len(str(p)) < 46 else '…/' + '/'.join(p.parts[-3:])
