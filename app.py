"""Starter file. Streamlit Cloud needs the name app.py, so do not rename it.

The latest app code is in app_29th_Dec.py.
"""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).parent / "app_29th_Dec.py"), run_name="__main__")
