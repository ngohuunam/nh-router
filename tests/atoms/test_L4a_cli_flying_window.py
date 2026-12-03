"""Native Tk tests use withdrawn roots and never show or focus windows."""
import threading
import time
import tkinter as tk

import pytest
from app.atoms.L4a_cli.cli_flying_window import FlyingWindow


@pytest.fixture
def window(tk_host):
    root = tk.Toplevel(tk_host)
    root.withdraw()
    app = FlyingWindow(root, lambda tab, limit: [], version='9.8.7')
    yield app
    app.close()


def _spin(app, condition):
    until = time.monotonic() + 2
    while not condition() and time.monotonic() < until:
        app.root.update()
        time.sleep(0.01)
    assert condition()


def test_native_controls_title_defaults_and_empty_state(window):
    assert '9.8.7' in window.root.title()
    assert window.topmost.get() is True
    assert window.limit == 5
    window.topmost.set(False)
    window.toggle_topmost()
    assert not window.root.attributes('-topmost')
    assert [window.tabs.tab(tab, 'text') for tab in window.tabs.tabs()] == ['Req', 'Prompt', 'Session']
    _spin(window, lambda: 'No recent' in window.status.get())
    assert window.root.state() == 'withdrawn'


def test_high_dpi_rows_fit_font_metrics(tk_host):
    previous = tk_host.tk.call('tk', 'scaling')
    tk_host.tk.call('tk', 'scaling', 3.0)
    root = tk.Toplevel(tk_host)
    root.withdraw()
    app = FlyingWindow(root, lambda tab, limit: [], version='dpi')
    try:
        from tkinter import ttk
        height = int(ttk.Style(root).lookup('Flying.Treeview', 'rowheight'))
        assert height >= app.rowfont.metrics('linespace') + 8
    finally:
        app.close()
        tk_host.tk.call('tk', 'scaling', previous)


def test_expand_collapse_and_tab_clear_stale_rows(window):
    window.render([{'time': '10:00', 'summary': 'old', 'detail': 'details', 'status': 'warning'}])
    assert len(window.tree.get_children()) == 1
    window.toggle_expanded()
    assert window.limit == 15
    assert window.expand_button['text'] == 'Collapse · 5'
    assert window.tree.get_children() == ()
    window.tabs.select(2)
    window.on_tab()
    assert window.tab == 'session'
    window.toggle_expanded()
    assert window.limit == 5


def test_fetch_runs_off_main_thread_and_renders_status_detail(tk_host):
    root = tk.Toplevel(tk_host)
    root.withdraw()
    thread_ids = []
    def fetch(tab, limit):
        thread_ids.append(threading.get_ident())
        return [{'time': 'now', 'summary': 'latest', 'detail': 'safe detail', 'status': 'error'}]
    app = FlyingWindow(root, fetch, version='test')
    try:
        _spin(app, lambda: len(app.tree.get_children()) == 1)
        row = app.tree.get_children()[0]
        assert app.tree.item(row, 'values') == ('now', 'latest')
        assert app.tree.item(row, 'tags') == ('error',)
        app.tree.selection_set(row)
        app.show_detail()
        assert app.detail.get() == 'safe detail'
        assert thread_ids and all(t != threading.get_ident() for t in thread_ids)
        assert 'Updated' in app.status.get()
    finally:
        app.close()


def test_stale_result_cannot_replace_current_tab(window):
    window.generation += 1
    window.pump.results.put((window.generation - 1, [{'summary': 'wrong tab'}], ''))
    window.poll()
    assert not window.tree.get_children()
    assert 'wrong tab' not in window.status.get()


def test_error_timeout_and_close_cancel_all_callbacks(window):
    window.render([{'summary': 'stale'}])
    window.generation += 1
    window.pump.results.put((window.generation, [], 'offline'))
    window.poll()
    assert 'offline' in window.status.get()
    assert not window.tree.get_children()
    window.waiting_since = time.monotonic() - 10
    window.poll()
    assert 'timed out' in window.status.get()
    window.close()
    assert window.closed and not window.after_ids
    window.close()
