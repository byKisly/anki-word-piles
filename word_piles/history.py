"""Private per-profile storage. Never write into Anki's collection."""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import time

from .core import study_day


def location(mw):
    return Path(mw.pm.profileFolder()) / "word-piles.sqlite3"


def retention_days(config):
    # Anki overlays saved values on the new defaults. v0.2 counted prior days only.
    old = config.get("previous")
    if isinstance(old, int) and 0 <= old < 3:
        return old + 1
    value = config.get("retention_days", 30)
    return max(1, min(365, value)) if type(value) is int else 30


def cutoff(rollover, days, now=None):
    today = study_day(int(time.time()*1000) if now is None else now, rollover)
    start = datetime.fromisoformat(today) - timedelta(days=max(1, min(365, days)) - 1)
    return int(start.replace(hour=rollover).timestamp()*1000)


def access(path, start, *, record=None, enable=None, clear=False, read=False):
    if not path.exists() and not enable:
        return False, {}
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=0.25)) as db, db:
        db.execute("pragma secure_delete=on")
        db.execute("create table if not exists attempts(id integer primary key,cid integer,rating integer,answer text)")
        if enable is not None:
            db.execute(f"pragma user_version={int(bool(enable))}")
        enabled = bool(db.execute("pragma user_version").fetchone()[0])
        if clear:
            db.execute("delete from attempts")
        else:
            db.execute("delete from attempts where id < ?", (start,))
        if enabled and record and record[0] >= start:
            db.execute("insert or ignore into attempts values(?,?,?,?)", record)
        data = {}
        if read:
            data = {(eid,cid,r): value for eid,cid,r,value in db.execute("select * from attempts")}
        return enabled, data


def capture(mw, reviewer, card, rating, config):
    if not getattr(reviewer, "typeCorrect", None):
        return
    value = getattr(reviewer, "typedAnswer", None)
    if not isinstance(value, str) or not location(mw).exists():
        return
    row = mw.col.db.first("select id,ease,type from revlog where cid=? order by id desc limit 1", card.id)
    if not row or row[1] != rating or row[2] not in range(4) or abs(time.time()*1000-row[0]) > 60000:
        return
    start = cutoff(mw.col.get_preferences().scheduling.rollover, retention_days(config))
    access(location(mw), start, record=(row[0],card.id,rating,value))
