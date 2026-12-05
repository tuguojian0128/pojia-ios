"""Persistent log panel; engine threads only enqueue records for the Tk thread."""
from __future__ import annotations

from collections import deque
import logging
from pathlib import Path
import queue
import re
import tkinter as tk
from tkinter import ttk

from pojia_ui import FONT_UI, QueueLogHandler
from pojia_widgets import CARD, FIELD, FG, MUT, GREEN, AMBER, BORDER, SELECT, Pill


class LogPanel(tk.Frame):
    def __init__(self, parent, logger, log_path, status):
        super().__init__(parent, bg=CARD, height=140, highlightthickness=1, highlightbackground=BORDER)
        self.pack_propagate(False)
        self.logger, self.status = logger, status
        self.lines = deque(maxlen=500)
        self.pending = queue.Queue()
        self.handler = QueueLogHandler(self.pending)
        self.handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', '%H:%M:%S'))
        logger.addHandler(self.handler)
        self.bind('<Destroy>', self._destroyed, add='+')

        header = tk.Frame(self, bg=CARD)
        header.pack(fill='x', padx=12)
        self.indicator = tk.Label(header, text='●', font=(FONT_UI, 8), bg=CARD, fg=GREEN)
        self.indicator.pack(side='left', padx=(0, 7))
        tk.Label(header, text='运行日志', font=(FONT_UI, 10, 'bold'), bg=CARD, fg=FG).pack(side='left')
        self.clear_button = Pill(header, '清空', self.clear, width=64)
        self.clear_button.pack(side='right')
        self.copy_button = Pill(header, '复制日志', self.copy, width=88)
        self.copy_button.pack(side='right', padx=(6, 6))
        tk.Label(header, textvariable=status, font=(FONT_UI, 9), bg=CARD, fg=MUT,
                 width=1, anchor='w').pack(side='left', fill='x', expand=True, padx=14)
        body = tk.Frame(self, bg=FIELD)
        body.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        self.text = tk.Text(body, height=4, bg=FIELD, fg=FG, font=(FONT_UI, 10),
                            wrap='word', bd=0, highlightthickness=0, padx=9, pady=4,
                            selectbackground=SELECT, state='disabled', spacing1=1, spacing3=1)
        self.scrollbar = ttk.Scrollbar(body, command=self.text.yview)
        self.text.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side='right', fill='y')
        self.text.pack(fill='both', expand=True)
        self.text.tag_configure('error', foreground='#efa59d')
        self.text.tag_configure('warning', foreground=AMBER)
        self.text.tag_configure('time', foreground=MUT)
        self._seed(Path(log_path))

    def _seed(self, path):
        try:
            with path.open('rb') as f:
                f.seek(0, 2)
                offset = max(0, f.tell() - 65536)
                f.seek(offset)
                lines = f.read().decode('utf-8', errors='replace').splitlines()
            if offset:
                lines = lines[1:]
            entries = []
            for line in lines[-80:]:
                line = re.sub(r'^\d{4}-\d{2}-\d{2} (\d{2}:\d{2}:\d{2}),\d+ ', r'\1 ', line)
                level = logging.ERROR if '[ERROR]' in line else logging.WARNING if '[WARNING]' in line else logging.INFO
                entries.append((level, line))
            self.append(entries)
        except OSError:
            pass

    def append(self, entries):
        follow = not self.lines or self.text.yview()[1] >= .99
        self.text.configure(state='normal')
        for level, message in entries:
            tag = 'error' if level >= logging.ERROR else 'warning' if level >= logging.WARNING else ''
            for line in message.splitlines():
                self.lines.append(line)
                start = self.text.index('end-1c')
                self.text.insert('end', line + '\n', (tag,) if tag else ())
                if re.match(r'\d{2}:\d{2}:\d{2}', line):
                    self.text.tag_add('time', start, start+'+8c')
                self.indicator.configure(fg='#efa59d' if level >= logging.ERROR else AMBER if level >= logging.WARNING else GREEN)
        count = int(self.text.index('end-1c').split('.')[0]) - 1
        if count > self.lines.maxlen:
            self.text.delete('1.0', f'{count-self.lines.maxlen+1}.0')
        self.text.configure(state='disabled')
        if follow:
            self.text.see('end')

    def drain(self):
        entries = []
        try:
            while True:
                entries.append(self.pending.get_nowait())
        except queue.Empty:
            pass
        if entries:
            self.append(entries)

    def copy(self):
        self.drain()
        self.clipboard_clear()
        self.clipboard_append('\n'.join(self.lines))
        self.status.set('运行日志已复制')

    def clear(self):
        self.drain()
        self.lines.clear()
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.configure(state='disabled')
        self.status.set('已清空显示的日志')

    def _destroyed(self, event):
        if event.widget is self:
            self.logger.removeHandler(self.handler)
            self.handler.close()
