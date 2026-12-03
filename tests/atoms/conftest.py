"""Share one withdrawn Tcl/Tk interpreter across native flying window tests."""
import tkinter as tk

import pytest


@pytest.fixture(scope='session')
def tk_host():
    host = tk.Tk()
    host.withdraw()
    errors = []
    host.report_callback_exception = lambda *args: errors.append(args)
    yield host
    host.destroy()
    assert errors == []
