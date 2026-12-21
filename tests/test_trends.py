import json
import sqlite3
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from trends.__main__ import run
from trends.score import tier

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2024,1,1,tzinfo=timezone.utc)


def post(i, handle='alpha', views=100, hours=72, **extra):
    pid = str(10000000000000 + i + (100 if handle=='beta' else 0))
    published = START + timedelta(days=i)
    return dict(dict(platform='tiktok', creator=handle, brand='Demo', placement='organic',
                     url=f'https://www.tiktok.com/@{handle}/video/{pid}', id=pid, views=views,
                     published=published.isoformat(), measured=(published+timedelta(hours=hours)).isoformat()),
                **extra)


class TrendTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.profile = dict(name='Test', market='GB')
        self.write('product', self.profile)

    def write(self, name, obj):
        (self.path/(name+'.json')).write_text(json.dumps(obj))

    def analyze(self, rows, library=None):
        self.write('intel', dict(self.profile, videos=rows))
        run(self.path, library)
        return json.loads((self.path/'trends/report.json').read_text())

    def test_thresholds_and_prior_only(self):
        self.assertEqual([tier(x) for x in (1.49,1.5,2,5,10)], ['ordinary','1.5x','2x','5x','10x'])
        history = [post(i,views=100+i) for i in range(13)]
        rows = self.analyze(history+[post(13,views=1065),post(14,views=9999,hours=24)])['rows']
        r = rows[0]
        self.assertEqual(r['score'], dict(value=1065, median=106.5, ratio=10, tier='10x'))
        self.assertEqual(r['baseline_ids'], [p['id'] for p in history[:0:-1]])
        self.assertEqual(r['confidence'], 'matched_72h')
        self.assertEqual(next(x for x in rows if x['id']==post(14)['id'])['reason'], 'too_fresh')

    def test_checkpoints_monotone_and_backfill(self):
        items = [post(i, views=h*(3 if i==12 else 1), hours=h)
                 for i in range(13) for h in (6,24,48,72)]
        r = self.analyze(items+items)['rows'][0]
        self.assertEqual(list(r['checkpoints']), ['6','24','48','72'])
        self.assertEqual(r['velocity']['per_hour'],3)
        latest = post(12, views=9, hours=100)
        r = self.analyze(items+[latest])['rows'][0]
        self.assertIsNone(r['velocity'])
        self.assertEqual(r['score']['value'],216)
        self.assertEqual(r['latest'],9)

    def test_skip_paid_partial_history_zero_and_ambiguous_time(self):
        history = [post(i,views=0) for i in range(12)]
        rows = self.analyze(history+[post(12),post(13,placement='paid'),post(14,placement='unknown')])['rows']
        self.assertEqual({x['reason'] for x in rows}, {'zero_median','paid','short_history'})
        history = [post(i,hours=100, published=post(i)['published'][:10]) for i in range(13)]
        self.assertEqual(self.analyze(history)['rows'][0]['confidence'],'screen')
        history[-1]['published']=history[-2]['published']
        self.assertFalse(self.analyze(history)['stats']['screened'])

    def test_carousel_comments(self):
        posts = [post(i,platform='reels',type='carousel',comments=50 if i==12 else 10,
                      id='alpha'+str(i),url='https://instagram.com/p/alpha'+str(i)) for i in range(13)]
        r = self.analyze(posts)['rows'][0]
        self.assertEqual((r['metric'],r['score']['ratio']),('comments',5))

    def test_offline_database_scope_and_repeat(self):
        path = self.path/'library.db'
        db = sqlite3.connect(path)
        db.executescript('CREATE TABLE posts(account_id,code,data,taken_at);'
                         'CREATE TABLE snapshots(account_id,code,seen_at,views,comments);')
        for handle in ('alpha','beta'):
            for i in range(13):
                p = post(i,handle)
                data = dict(url=p['url'], type='video', seenAt=p['measured'],views=100)
                db.execute('INSERT INTO posts VALUES(?,?,?,?)',('tt/'+handle,p['id'],json.dumps(data),p['published']))
                db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)',('tt/'+handle,p['id'],p['measured'],100,None))
        db.commit()
        db.close()
        before = path.read_bytes()
        a = self.analyze([post(12,placement='unknown')],path)
        self.assertEqual(a['stats']['library_new_posts'],12)
        self.assertEqual((a['stats']['linked'],a['stats']['samples']),(1,13))
        self.assertEqual(a, self.analyze([post(12,placement='unknown')],path))
        self.assertEqual(before,path.read_bytes())
        self.write('trend-sources',dict(accounts=[dict(platform='tiktok',creator='alpha',official=True,brand='Demo')]))
        self.assertEqual(self.analyze([],path)['stats']['linked'],13)

    def test_visual_support_distinct_creators_and_escape(self):
        rows = [post(i,h,300 if i>=12 else 100) for h in ('alpha','beta') for i in range(14)]
        notes = {p['id']:dict(creator=p['creator'],platform=p['platform'],kind='Question',
                             visual=p['creator']=='alpha', scene='<script>bad()</script>') for p in rows}
        self.write('hook-audit',dict(records=notes))
        self.assertEqual(self.analyze(rows)['stats']['confirmed_patterns'],0)
        self.assertNotIn('<script>',(self.path/'trends/index.html').read_text())
        for note in notes.values():
            note['visual']=True
        self.write('hook-audit',dict(records=notes))
        self.assertEqual(self.analyze(rows)['stats']['confirmed_patterns'],1)

    def test_guard_blocks_network_and_processes(self):
        code = """import socket, subprocess, sys
from trends.__main__ import offline
sys.addaudithook(offline)
for attempt in (socket.socket, lambda: subprocess.run(['no-process'])):
    try: attempt()
    except PermissionError: continue
    raise AssertionError('Offline guard missing')
"""
        subprocess.run([sys.executable,'-B','-S','-E','-c',code],check=True,cwd=ROOT)

    def test_research_promotes_only_matched_and_rejects_stale_output(self):
        rows=[post(i,views=400 if i==12 else 100) for i in range(13)]
        rows.append(post(20,'beta',9999,placement='unknown'))
        self.analyze(rows)
        def first():
            subprocess.run([sys.executable,'-B',str(ROOT/'production/run.py'),str(self.path),
                            '--local','--shortlist-only'],cwd=ROOT,check=True,capture_output=True)
            return json.loads((self.path/'production/shortlist.json').read_text())[0]
        self.assertEqual(first()['trend']['ratio'],4)
        self.write('intel',dict(self.profile,videos=rows[::-1]))
        self.assertEqual(first()['views'],9999)
        self.assertNotIn('trend',first())

    def test_scope_and_links(self):
        self.write('intel',dict(self.profile,name='Another',videos=[]))
        with self.assertRaises(ValueError):
            run(self.path)
        self.write('intel',dict(self.profile,videos=[]))
        (self.path/'trends').symlink_to(self.path)
        with self.assertRaises(ValueError):
            run(self.path)

    def test_snapshot_keeps_historical_support_out_of_week(self):
        from trends.hooks import review_window
        index=dict(search={'topic':['topic']},hooks=[])
        rows=[]
        for code,handle,days in [('1','a',7),('2','a',7),('3','b',30),('4','c',7)]:
            rows.append(dict(platform='tiktok',id=code,window_days=days,brand='Other',
                type='video',placement='unknown',reason=None,score={'ratio':2}))
            index['hooks'].append(dict(platform='tiktok',id=code,topics=[],matches={'topic':['topic']},
                creator=handle,evidence='caption' if handle=='c' else 'visual',opening='demo',
                format='Question',placement='unknown',confidence='screen'))
        self.assertFalse(review_window(index,rows,7)['repeated'])
        self.assertEqual(review_window(index,rows,30)['repeated'][0]['supporters'],['a','b'])
        index['hooks'][2]['matches']={}
        self.assertFalse(review_window(index,rows,30)['repeated'])

    def test_topic_lookup_and_html(self):
        self.profile['topics']=[{'keyword':'reports'}]
        self.write('product',self.profile)
        self.write('trend-sources',dict(topicTerms={'reports':['weekly update']}))
        t=datetime.now(timezone.utc)-timedelta(days=4)
        row=post(1,published=t.isoformat(),measured=(t+timedelta(days=3)).isoformat())
        self.write('hook-audit',dict(records={row['id']:dict(creator='alpha',platform='tiktok',
            caption='WEEKLY UPDATE',kind='<script>bad()</script>',visual=True,scene='Show a chart')}))
        result=self.analyze([row])
        candidate=result['review'][0]['candidates'][0]
        self.assertEqual(candidate['topics'],['reports'])
        self.assertEqual(candidate['reason'],'short_history')
        self.assertNotIn('<script>',(self.path/'trends/index.html').read_text())
