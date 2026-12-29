"""Starter file. Streamlit Cloud needs the name app.py, so do not rename it.

The latest app code is in app_29th_Dec.py.
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).parent

# After an update on GitHub, drop any old copy of our files still held in memory
_seen = sys.__dict__.setdefault("_urjaos_file_times", {})
for _f in HERE.glob("*_29th_Dec.py"):
    _t = _f.stat().st_mtime_ns
    if _seen.get(_f.stem) != _t:
        sys.modules.pop(_f.stem, None)
        _seen[_f.stem] = _t

runpy.run_path(str(HERE / "app_29th_Dec.py"), run_name="__main__")
