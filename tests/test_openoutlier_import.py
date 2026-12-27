"""Synthetic OpenOutlier data only. No bridge, browser or personal library."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trends.__main__ import run
from trends.collect import collect, read
from trends.discovery import run as discover
from trends.momentum import growth


class ImportTests(unittest.TestCase):
    code = '10000000000001'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        self.start = self.now - timedelta(hours=7)
        self.library = self.root/'library.db'
        self.profile = dict(name='Demo', market='GB')
        self.write('product', self.profile)
        self.write('trend-sources', dict(accounts=[
            dict(platform='tiktok', creator='alpha', official=True, brand='Example')]))
        with closing(sqlite3.connect(self.library)) as db:
            db.executescript("""
            CREATE TABLE posts(account_id,code,data,taken_at);
            CREATE TABLE snapshots(account_id,code,seen_at,views,comments);
            INSERT INTO posts VALUES ('tt/other','other','broken',0);
            """)

    def write(self, name, value):
        (self.root/(name+'.json')).write_text(json.dumps(value))

    def sync(self, hour, views, **fields):
        seen = self.start + timedelta(hours=hour)
        data = dict(owner='tt/alpha', type='video', seenAt=int(seen.timestamp()*1000),
                    url='https://www.tiktok.com/@alpha/video/'+self.code, views=views,
                    caption='Version history <script>bad()</script>')
        data.update(fields)
        with closing(sqlite3.connect(self.library)) as db, db:
            db.execute("DELETE FROM posts WHERE account_id='tt/alpha'")
            db.execute("INSERT INTO posts VALUES ('tt/alpha',?,?,?)",
                       (self.code, json.dumps(data), int(self.start.timestamp()*1000)))
            # Store.applySync writes later changed counts at sync time.
            timestamp = data['seenAt'] + (3600000 if hour > 1 else 0)
            db.execute("INSERT INTO snapshots VALUES ('tt/alpha',?,?,?,0)", (self.code, timestamp, views))

    def test_delayed_sync_is_not_an_observation(self):
        for i, v in [(1,10),(3,30),(5,90)]:
            self.sync(i,v)
        before = self.library.read_bytes()
        posts, stats = collect(self.root, self.library, self.now)
        self.assertEqual(list(posts[0]['samples']), [self.start+timedelta(hours=5)])
        self.assertIsNone(growth(posts[0], self.now))
        self.assertEqual(stats['library_unverified'], 3)
        self.assertEqual(before, self.library.read_bytes())

    def test_repeat_and_out_of_order_captures(self):
        for hour, views in [(1,10),(5,90),(3,30),(5,90)]:
            self.sync(hour,views)
            run(self.root, self.library)
        posts, stats = collect(self.root, self.library, self.now)
        self.assertEqual(stats['samples'], 3)
        self.assertEqual(growth(posts[0], self.now)['ratio'], 3)
        self.assertFalse(collect(self.root,None,self.now)[0])
        self.write('product', dict(self.profile,name='Other'))
        self.assertEqual(collect(self.root,self.library,self.now)[1]['samples'],1)
        self.write('trend-sources', {})
        self.assertFalse(collect(self.root,self.library,self.now)[0])

    def test_paid_and_caption(self):
        for flag in ('paidPartnership','promoted'):
            self.sync(1, 120, **{flag: True})
            index = {}
            posts, _ = collect(self.root, self.library, self.now, text_index=index)
            self.assertEqual(posts[0]['placement'], 'paid')
            self.assertIn('Version history', index['tiktok',self.code][1])
        result = discover(self.root, ['version history'], library=self.library)
        self.assertEqual(result['matches'], 1)
        self.assertEqual(read(self.root/'trends/discovery/report.json')['hits'][0]['reason'],'paid')
        self.assertNotIn('<script>', Path(result['report']).read_text())

    def test_closed_and_open_wal_and_bad_row(self):
        self.sync(1, 10)
        with closing(sqlite3.connect(self.library)) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute("INSERT INTO posts VALUES ('tt/alpha','bad','{',0)")
            db.commit()
            active = collect(self.root,self.library,self.now)
        closed = collect(self.root,self.library,self.now)
        self.assertEqual(active, closed)
        self.assertEqual(closed[1]['invalid'],1)
        self.assertEqual(closed[1]['samples'],1)

    def test_equal_counts_at_distinct_observations(self):
        for i in (1,3,5):
            self.sync(i, 10)
            run(self.root,self.library)
        post = collect(self.root,self.library,self.now)[0][0]
        self.assertEqual(len(post['samples']),3)
        self.assertFalse(growth(post,self.now)['accelerating'])

    def test_conflicting_same_event_cannot_trigger_growth(self):
        for hour, views in [(1,10),(3,30),(5,40),(5,90)]:
            self.sync(hour,views)
            run(self.root,self.library)
        posts, stats = collect(self.root,self.library,self.now)
        self.assertEqual(stats['conflicts'],1)
        self.assertIsNone(growth(posts[0],self.now))

    def test_scoped_reels_and_tiktok_with_identical_ids(self):
        self.sync(1,10)
        self.write('trend-sources', dict(accounts=[
            dict(platform=net, creator='alpha', official=True, brand='Demo')
            for net in ('tiktok','reels')]))
        with closing(sqlite3.connect(self.library)) as db, db:
            data = dict(owner='alpha', type='reel', url='https://www.instagram.com/reel/'+self.code+'/',
                        seenAt=self.now.isoformat(),views=200)
            db.execute("INSERT INTO posts VALUES ('alpha',?,?,?)",
                       (self.code,json.dumps(data),self.start.isoformat()))
        self.write('hook-audit',dict(records={self.code:dict(creator='alpha',hook='legacy'),
            'reels:'+self.code:dict(creator='alpha',platform='reels',hook='Reviewed')}))
        signals=self.root/'production/signals'
        signals.mkdir(parents=True)
        (signals/(self.code+'.json')).write_text('{"change_seconds":[1]}')
        run(self.root,self.library)
        hooks={h['platform']:h for h in read(self.root/'trends/hooks.json')['hooks']}
        self.assertEqual(hooks['reels']['hook'],'Reviewed')
        self.assertIsNone(hooks['tiktok']['hook'])
        self.assertTrue(all(not h['first_3s'] for h in hooks.values()))
