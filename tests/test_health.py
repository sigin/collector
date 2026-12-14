import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from collector.health import check

class TestHealth(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/'data'/'sample'/'latest.json'
        self.path.parent.mkdir(parents=True)
        self.monitor={'id':'sample','due':'10:15','grace_minutes':60,'require_price':True}
        self.now=dt.datetime.fromisoformat('2026-12-14T19:00:00+00:00')
    def write(self,**changes):
        payload={'monitor':'sample','date':'2026-12-14','run_at':'2026-12-14T13:20:00+00:00','status':'partial','observations':[{'data':{'price':1000}}]}
        self.path.write_text(json.dumps(dict(payload,**changes)))
    def result(self,now=None):
        return check(self.root,self.monitor,'America/Sao_Paulo',now or self.now)
    def test_missing(self):
        self.assertEqual(self.result()['state'],'missing')
        self.assertTrue(self.result()['overdue'])
    def test_stale(self):
        self.write(date='2026-12-13',run_at='2026-12-13T13:20:00+00:00')
        self.assertEqual(self.result()['state'],'stale')
        self.assertFalse(self.result()['usable_today'])
    def test_partial_with_price(self):
        self.write()
        self.assertEqual(self.result()['state'],'partial')
        self.assertTrue(self.result()['usable_today'])
    def test_failed(self):
        self.write(status='failed')
        self.assertFalse(self.result()['usable_today'])
    def test_missing_price(self):
        self.write(observations=[{'data':{'price':None}}])
        self.assertEqual(self.result()['state'],'failed')
    def test_before_deadline(self):
        self.assertFalse(self.result(dt.datetime.fromisoformat('2026-12-14T13:00:00+00:00'))['overdue'])
    def test_wrong_monitor(self):
        self.write(monitor='another')
        self.assertEqual(self.result()['state'],'invalid')
    def test_future(self):
        self.write(run_at='2026-12-14T22:00:00+00:00')
        self.assertEqual(self.result()['state'],'invalid')
    def test_local_date(self):
        self.write(date='2026-12-13',run_at='2026-12-14T01:00:00+00:00')
        self.assertEqual(self.result()['state'],'stale')
    def test_invalid_file(self):
        self.path.write_text('not JSON')
        self.assertEqual(self.result()['state'],'invalid')
