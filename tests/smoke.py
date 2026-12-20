"""Offscreen Anki / Qt checks on synthetic data only."""
import os
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from anki.collection import Collection
from anki.lang import set_lang
from aqt.qt import QApplication
from aqt.reviewer import Reviewer

set_lang("en")
app = QApplication([])
pkg = types.ModuleType("check")
pkg.__path__ = [str(Path(__file__).resolve().parents[1]/"word_piles")]
sys.modules["check"] = pkg
from check import ui, history, service

with tempfile.TemporaryDirectory() as tmp:
    col = Collection(str(Path(tmp)/"collection.anki2"))
    try:
        cfg = {"language":"ru"}
        ns = types.SimpleNamespace
        ui.mw = ns(col=col, pm=ns(profileFolder=lambda:tmp),addonManager=ns(getConfig=lambda _:cfg))
        path = history.location(ui.mw)
        note = col.new_note(col.models.current())
        note.fields[:2] = ["example","пример"]
        col.add_note(note,1)
        card = note.cards()[0]
        now = int(time.time()*1000)-200
        yesterday = now-86400000
        for eid in (yesterday,now):
            col.db.execute("insert into revlog values (?,?,0,1,1,1,0,100,0)",eid,card.id)
        reviewer = ns(typeCorrect="пример",_showAnswer=lambda:None)
        Reviewer._onTypedAnswer(reviewer,"попытка")
        history.capture(ui.mw,reviewer,card,1,cfg)
        assert not path.exists()
        history.access(path,0,enable=True)
        history.access(path,0,record=(yesterday,card.id,1,"yesterday-only"))
        history.capture(ui.mw,reviewer,card,1,cfg)
        for lang in ("ru","en"):
            cfg["language"] = lang
            w = ui.WordPilesDialog(None,"test")
            snap = service.read_snapshot(col,w.options())
            w.loaded(snap)
            assert len(w.rows[1])==1
            w.tables[0].selectRow(0)
            text = w.export(w.selected_rows(),"ai",cfg)
            assert "попытка" in text and "yesterday-only" not in text, text
            w.first.setCurrentIndex(2)
            assert len(w.rows[0])==1 and w.rows[0][0]["ratings"][0]==2
            assert "yesterday-only" in w.export(w.selected_rows(),"ai",cfg)
            settings = ui.SettingsDialog(w,snap.models,w.options())
            assert settings.record.isChecked() and settings.result_config()["threshold"]==3
            assert settings.result_config()["retention_days"] == 30
            for days in (1, 7, 30, 365):
                settings.spins["retention_days"].setValue(days)
                assert settings.result_config()["retention_days"] == days
            settings.choice.setCurrentIndex(3)
            assert "_path" not in settings.result_config()
            w.show()
            app.processEvents()
            w.close()
        col.db.execute("delete from revlog where id=?",now)
        assert not service.read_snapshot(col,w.options()).histories[note.id].active
        assert len(history.access(path,now,read=True)[1]) == 1
        assert not history.access(path,0,clear=True,read=True)[1]
        print("PASS: synthetic reviews, typed callback, opt-in, range, Qt RU/EN, recovery evidence, expiry and clear")
    finally:
        col.close()
