"""[ATOM] L4a_cli/cli_flying_window — Native compact live log window
Layer: L4a_cli
CLI: nhctl flying-logs | Tool: none
Tx: none | Inputs: fetcher(tab, limit), version -> Outputs: int
"""
from __future__ import annotations

from datetime import datetime
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable

from app.atoms.L4a_cli.cli_flying_platform import FetchPump, enable_dpi, monitor_workarea, place_window

Rows = list[dict[str, str]]


class FlyingWindow:
    """Tk owns every widget and timer, the pump owns only callback execution."""

    def __init__(self, root: tk.Tk, fetcher: Callable[[str, int], Rows], *, version: str) -> None:
        self.root, self.closed, self.expanded = root, False, False
        self.after_ids: set[str] = set()
        self.tab, self.limit, self.generation = 'req', 5, 0
        self.waiting_since: float | None = None
        self.next_refresh = 0.0
        self.rows: dict[str, dict[str, str]] = {}
        self.topmost = tk.BooleanVar(root, value=True)
        self.status = tk.StringVar(root, value='Loading…')
        self.detail = tk.StringVar(root, value='Select a row for details')
        root.title(f'NH Router · Live Logs · v{version}')
        root.configure(background='#101827')
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._build(version)
        root.attributes('-topmost', True)
        root.update_idletasks()
        place_window(root, False)
        self.workarea = monitor_workarea(root)
        self.pump = FetchPump(fetcher)
        self.request()
        self._after(100, self.poll)

    def _build(self, version: str) -> None:
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('Flying.TFrame', background='#101827')
        style.configure('Flying.TLabel', background='#101827', foreground='#b8c5d8', font=('Segoe UI', 9))
        style.configure('Title.Flying.TLabel', foreground='#f1f5fb', font=('Segoe UI', 11, 'bold'))
        scale = self.root.winfo_fpixels('1i') / 96.0
        font = self.rowfont = tkfont.Font(root=self.root, font=('Segoe UI', 9))
        rowheight = max(round(27 * scale), font.metrics('linespace') + 8)
        style.configure('Flying.TButton', background='#22324a', foreground='#eff6ff', padding=(8, 2))
        style.configure('Flying.TCheckbutton', background='#101827', foreground='#b8c5d8')
        style.configure('Flying.TNotebook', background='#101827', borderwidth=0)
        style.configure('Flying.TNotebook.Tab', background='#1b2940', foreground='#c7d4e5', padding=(10, 2))
        style.map('Flying.TNotebook.Tab', background=[('selected', '#28486b')],
                  foreground=[('selected', '#ffffff')])
        style.configure('Flying.Treeview', background='#172235', fieldbackground='#172235', foreground='#dce6f3',
                        rowheight=rowheight, borderwidth=0, font=font)
        style.configure('Flying.Treeview.Heading', background='#22324a', foreground='#b8c5d8', font=('Segoe UI', 9))
        style.map('Flying.Treeview', background=[('selected', '#28486b')])
        shell = ttk.Frame(self.root, style='Flying.TFrame', padding=10)
        shell.pack(fill='both', expand=True)
        header = ttk.Frame(shell, style='Flying.TFrame')
        header.pack(fill='x', pady=(0, 8))
        ttk.Label(header, text='NH ROUTER', style='Title.Flying.TLabel').pack(side='left')
        ttk.Label(header, text=f'v{version} · LIVE', style='Flying.TLabel').pack(side='right')
        controls = ttk.Frame(shell, style='Flying.TFrame')
        controls.pack(fill='x', pady=(0, 8))
        self.expand_button = ttk.Button(controls, text='Expand · 15', command=self.toggle_expanded, width=15, style='Flying.TButton')
        self.expand_button.pack(side='right')
        ttk.Checkbutton(controls, text='Always on top', variable=self.topmost,
                        command=self.toggle_topmost, style='Flying.TCheckbutton').pack(side='left')
        self.tabs = ttk.Notebook(shell, style='Flying.TNotebook')
        self.tabs.pack(fill='x', pady=(0, 5))
        for label in ('Req', 'Prompt', 'Session'):
            self.tabs.add(ttk.Frame(self.tabs), text=label)
        self.tabs.bind('<<NotebookTabChanged>>', self.on_tab)
        table = ttk.Frame(shell, style='Flying.TFrame')
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('time', 'summary'), show='headings', height=5, style='Flying.Treeview')
        self.tree.heading('time', text='Time')
        self.tree.heading('summary', text='Latest activity')
        self.tree.column('time', width=76, minwidth=40, stretch=False)
        self.tree.column('summary', width=390, minwidth=60, stretch=True)
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        for status, color in (('ok', '#b6e6d1'), ('warning', '#f4cf83'), ('error', '#ffaaaa')):
            self.tree.tag_configure(status, foreground=color)
        self.tree.bind('<<TreeviewSelect>>', self.show_detail)
        ttk.Label(shell, textvariable=self.detail, style='Flying.TLabel', anchor='w').pack(fill='x', pady=(7, 3))
        ttk.Label(shell, textvariable=self.status, style='Flying.TLabel').pack(fill='x')
        self.root.bind('<Escape>', lambda event: self.close())

    def _after(self, delay: int, callback: Callable[[], None]) -> None:
        def invoke() -> None:
            self.after_ids.discard(handle)
            if not self.closed:
                callback()
        handle = self.root.after(delay, invoke)
        self.after_ids.add(handle)

    def request(self) -> None:
        if self.closed:
            return
        self.generation = self.pump.request(self.tab, self.limit)
        self.waiting_since = time.monotonic()
        self.status.set(f'Loading {self.tab}…')

    def on_tab(self, event: object = None) -> None:
        selected = ('req', 'prompt', 'session')[self.tabs.index(self.tabs.select())]
        if selected != self.tab:
            self.tab = selected
            self.render([])
            self.request()

    def toggle_expanded(self) -> None:
        self.expanded = not self.expanded
        self.limit = 15 if self.expanded else 5
        self.expand_button.configure(text='Collapse · 5' if self.expanded else 'Expand · 15')
        self.tree.configure(height=self.limit)
        place_window(self.root, self.expanded)
        self.render([])
        self.request()

    def toggle_topmost(self) -> None:
        self.root.attributes('-topmost', self.topmost.get())

    def render(self, rows: Rows) -> None:
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        self.detail.set('Select a row for details' if rows else 'No activity to display')
        for row in rows[:self.limit]:
            status = row.get('status', 'ok')
            key = self.tree.insert('', 'end', values=(row.get('time', ''), row.get('summary', '')),
                                   tags=(status if status in ('ok', 'warning', 'error') else 'ok',))
            self.rows[key] = row

    def show_detail(self, event: object = None) -> None:
        selection = self.tree.selection()
        if selection and selection[0] in self.rows:
            row = self.rows[selection[0]]
            self.detail.set(row.get('detail') or row.get('summary', ''))

    def poll(self) -> None:
        if self.closed:
            return
        now = time.monotonic()
        for generation, rows, error in self.pump.drain():
            if generation != self.generation:
                continue
            self.waiting_since = None
            self.next_refresh = now + 2.0
            self.render(rows if not error else [])
            if error:
                self.status.set(f'Refresh failed · {error[:100]} · retrying in 2s')
            else:
                stamp = datetime.now().strftime('%H:%M:%S')
                self.status.set(f'Updated {stamp} · {len(rows)} latest' if rows else f'No recent {self.tab} activity · {stamp}')
        if self.waiting_since is not None and now - self.waiting_since > 5.0:
            self.render([])
            self.status.set('Refresh timed out · waiting for source · close remains available')
        elif self.waiting_since is None and now >= self.next_refresh:
            self.request()
        workarea = monitor_workarea(self.root)
        if workarea != self.workarea:
            self.workarea = workarea
            place_window(self.root, self.expanded)
        self._after(100, self.poll)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        for handle in self.after_ids:
            self.root.after_cancel(handle)
        self.after_ids.clear()
        self.pump.close()
        self.root.destroy()


def run_flying_window(fetcher: Callable[[str, int], Rows], *, version: str) -> int:
    """Run on the process main thread; callback I/O must have its own timeout."""
    enable_dpi()
    root = tk.Tk()
    root.withdraw()
    window = FlyingWindow(root, fetcher, version=version)
    root.deiconify()
    try:
        root.mainloop()
    finally:
        window.close()
    return 0
