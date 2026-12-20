from datetime import datetime
import sys
import types
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

pkg = types.ModuleType("retention_check")
pkg.__path__ = [str(Path(__file__).resolve().parents[1]/"word_piles")]
sys.modules[pkg.__name__] = pkg
from retention_check.history import cutoff, retention_days, access


def ms(day):
    return int(datetime.fromisoformat(day).timestamp()*1000)


class Retention(TestCase):
    def test_defaults(self):
        for cfg in ({}, {"previous":3}, {"previous":3,"retention_days":30}):
            self.assertEqual(retention_days(cfg),30)
        for previous in range(3):
            self.assertEqual(retention_days({"previous":previous,"retention_days":30}),previous+1)

    def test_limits(self):
        for n,want in [(0,1),(366,365),(7,7),(None,30)]:
            self.assertEqual(retention_days({"retention_days":n}),want)

    def test_rollover(self):
        self.assertEqual(cutoff(14,30,ms("2026-12-20 14:00")),ms("2026-11-21 14:00"))
        self.assertEqual(cutoff(14,30,ms("2026-12-20 13:59")),ms("2026-11-20 14:00"))
        self.assertEqual(cutoff(14,1,ms("2026-12-20 13:59")),ms("2026-12-19 14:00"))

    def test_storage(self):
        with TemporaryDirectory() as folder:
            db=Path(folder)/"test.sqlite3"
            start=ms("2026-11-21 14:00")
            for t in (start-1,start,start+1):
                access(db,0,enable=True,record=(t,1,2,"test"))
            self.assertEqual(len(access(db,start,read=True)[1]),2)
            self.assertFalse(access(db,start+2,read=True)[1])
