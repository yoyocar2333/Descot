"""Keep the archived test's script imports local to this collection."""
import sys
from pathlib import Path

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    if not isinstance(collector, pytest.Module) or collector.path != Path(__file__).with_name("test_windows.py"):
        return (yield)
    # The frozen 12/14 suite also imports an unrelated top-level experiment.py.
    # Restore the caller's module cache and search order in either collection order.
    paths = sys.path[:]
    names = ("experiment", "windows", "flow")
    previous = {k: sys.modules.pop(k) for k in names if k in sys.modules}
    try:
        return (yield)
    finally:
        sys.path[:] = paths
        for k in names:
            sys.modules.pop(k, None)
        sys.modules.update(previous)
