"""Shared native controls and a restrained dark palette for the workbench."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from pojia_ui import capsule, rr, FONT_UI

BG, SIDEBAR, CARD, FIELD = '#141b26', '#101622', '#192333', '#111925'
FG, MUT, BLUE, BORDER = '#edf2fa', '#91a0b6', '#a6b8df', '#28364a'
GREEN, AMBER = '#89c7af', '#e0b97a'


class Pill(tk.Canvas):
    def __init__(self, parent, text, command, primary=False, width=108):
        super().__init__(parent, width=width, height=38, highlightthickness=0, bg=parent.cget('bg'))
        self.command, self.primary, self.label = command, primary, text
        self.normal = BLUE if primary else '#263448'
        self.active = False
        self.enabled = True
        self.shape = capsule(self, 1, 2, width - 1, 36, fill=self.normal, outline='')
        self.caption = self.create_text(width / 2, 19, text=text, fill='#162338' if primary else FG,
                                        font=(FONT_UI, 10))
        self.bind('<Enter>', lambda _: self._paint(True))
        self.bind('<Leave>', lambda _: self._paint())
        self.bind('<Button-1>', self.invoke)
        self.bind('<Return>', self.invoke)
        self.bind('<space>', self.invoke)
        self.bind('<FocusIn>', lambda _: self.itemconfigure(self.shape, outline=BLUE, width=1))
        self.bind('<FocusOut>', lambda _: self.itemconfigure(self.shape, outline=''))
        self.configure(takefocus=True, cursor='hand2')

    def invoke(self, _=None):
        if self.enabled:
            self.command()

    def _paint(self, hover=False):
        color = '#354b6b' if self.active else '#bdccee' if self.primary and hover else \
            '#30425a' if hover else self.normal
        self.itemconfigure(self.shape, fill=color if self.enabled else '#202b3b')
        self.itemconfigure(self.caption, fill=('#162338' if self.primary else FG) if self.enabled else MUT)

    def set_active(self, value):
        self.active = value
        self._paint()

    def set_enabled(self, value):
        self.enabled = value
        self.configure(cursor='hand2' if value else 'arrow')
        self._paint()


class Navigation(tk.Canvas):
    def __init__(self, parent, text, symbol, command):
        super().__init__(parent, width=174, height=46, bg=SIDEBAR, highlightthickness=0, takefocus=True, cursor='hand2')
        self.active = False
        self.normal = SIDEBAR
        self.shape = rr(self, 1, 1, 173, 45, 11, fill=SIDEBAR, outline='')
        self.create_text(26, 23, text=symbol, font=(FONT_UI, 14), fill=MUT, tags='icon')
        self.create_text(51, 23, text=text, anchor='w', font=(FONT_UI, 11), fill=MUT, tags='caption')
        self.dot = self.create_oval(157, 20, 163, 26, fill=BLUE, outline='', state='hidden')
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
        self.itemconfigure(self.shape, fill='#27364d' if self.active else '#1b2637' if hover else SIDEBAR)
        self.itemconfigure('caption', fill=FG if self.active else MUT)
        self.itemconfigure('icon', fill=BLUE if self.active else MUT)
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
        color = '#84683d' if pending else '#28a875' if on else '#3b485c'
        if not enabled and not on:
            color = '#263245'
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
                borderwidth=0, padding=(10, 8), lightcolor=FIELD, darkcolor=FIELD, bordercolor=FIELD)
    s.layout('TEntry', [('Entry.padding', {'sticky': 'nswe', 'children': [('Entry.textarea', {'sticky': 'nswe'})]})])
    s.configure('TCombobox', fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=MUT,
                borderwidth=0, padding=(9, 7), arrowsize=13, lightcolor=FIELD, darkcolor=FIELD, bordercolor=FIELD)
    s.map('TCombobox', fieldbackground=[('readonly', FIELD)], foreground=[('readonly', FG)],
          background=[('active', '#25354b')], bordercolor=[('focus', '#526b91')])
    s.configure('Treeview', background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=43,
                borderwidth=0, relief='flat')
    s.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
    s.configure('Treeview.Heading', background=CARD, foreground=MUT, font=(FONT_UI, 9),
                padding=(12, 12), relief='flat', borderwidth=0)
    s.layout('Treeview.Heading', [('Treeheading.cell', {'sticky': 'nswe'}),
                                ('Treeheading.padding', {'sticky': 'nswe', 'children': [
                                    ('Treeheading.text', {'sticky': 'we'})]})])
    s.map('Treeview.Heading', background=[('active', '#24334a')])
    s.map('Treeview', background=[('selected', '#2d4262')], foreground=[('selected', '#f2f5fb')])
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
