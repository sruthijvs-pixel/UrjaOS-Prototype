"""Small SQLite store for supervisor decisions, one workspace per visitor."""
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

DB = Path(tempfile.gettempdir()) / "urjaos.db"
IST = timezone(timedelta(hours=5, minutes=30))


def _con():
    c = sqlite3.connect(DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS decisions(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ws TEXT, at TEXT,
        action TEXT, decision TEXT, supervisor TEXT, note TEXT)""")
    return c


def record(ws, action, decision, supervisor, note=""):
    with closing(_con()) as c, c:
        c.execute("INSERT INTO decisions(ws,at,action,decision,supervisor,note) VALUES(?,?,?,?,?,?)",
                  (ws, datetime.now(IST).strftime("%Y-%m-%d %H:%M"), action, decision, supervisor, note))


def history(ws):
    with closing(_con()) as c:
        return pd.read_sql_query(
            "SELECT at, action, decision, supervisor, note FROM decisions WHERE ws=? ORDER BY id DESC",
            c, params=(ws,))


def latest(ws):
    h = history(ws)
    return {} if h.empty else h.drop_duplicates("action").set_index("action").decision.to_dict()


def reset(ws):
    with closing(_con()) as c, c:
        c.execute("DELETE FROM decisions WHERE ws=?", (ws,))
