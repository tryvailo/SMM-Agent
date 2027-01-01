import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trends.discovery import run
from trends.selection import blind_rank
from trends.storage import read, save


class SelectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name).resolve()
        self.root = self.p/'trends'/'discovery'
        save(self.p/'product.json', dict(name='Paper', market='GB', topics=[
            dict(keyword='backup plan'), dict(keyword='restore files')]))
        self.rows = []
        for i, name in enumerate(('aaa', 'bbb', 'ccc', 'ddd', 'eee', 'fff')):
            self.rows.append(dict(platform='tiktok', creator=name,
                                  url=f'https://www.tiktok.com/@{name}/video/{900000000000+i}',
                                  caption='Restore files after a deleted draft' if i < 4 else 'Backup plan'))
        save(self.p/'search-results.json', self.rows)
        self.keys = [f'tiktok:{900000000000+i}' for i in range(6)]
        run(self.p)

    def vote(self, idx, decision='yes', reason='A deleted draft costs time', **kw):
        return run(self.p, review=self.keys[idx], decision=decision, reason=reason, **kw)

    def data(self):
        return read(self.root/'report.json')['selection']

    def query(self):
        return next(q for q in self.data()['queries'] if q['platform']=='tiktok' and q['term']=='restore files')

    def test_reason_only_feedback_and_explicit_cue(self):
        self.vote(0)
        item = next(i for i in self.data()['queue'] if i['key']==self.keys[1])
        self.assertEqual(item['fit'], 'similar_yes')
        self.vote(1,'no','<script>unsafe</script>',cue='restore files')
        self.assertEqual(next(i for i in self.data()['queue'] if i['key']==self.keys[2])['fit'],'mixed')
        html = (self.root/'index.html').read_text()
        self.assertIn('&lt;script&gt;unsafe',html)
        self.assertNotIn('<script>',html)
        self.assertNotIn(self.keys[0], [r['key'] for r in self.data()['queue']])

    def test_duplicate_scans_changes_reset_and_denominators(self):
        self.vote(0)
        self.vote(0)
        run(self.p)
        self.assertEqual(len(read(self.root/'memory.json')['events']),1)
        self.assertEqual(len(read(self.root/'memory.json')['searches']),1)
        self.assertEqual(self.query()['pending'],3)
        self.assertEqual(self.query()['rate'],1)
        self.vote(0,'no','irrelevant')
        self.assertEqual(self.query()['rate'],0)
        self.vote(0,'reset',None)
        self.assertIsNone(self.query()['rate'])
        self.assertEqual(self.query()['matched'],4)
        self.assertEqual(len(read(self.root/'memory.json')['events']),3)

    def test_priority_is_per_platform_and_preserves_explicit_queries(self):
        for i in range(3):
            self.vote(i)
        with patch('trends.discovery.public_scan',return_value=([],[])) as scan:
            run(self.p,public=True)
            order=scan.call_args.kwargs['ordered']
            self.assertEqual(order['tiktok'][0],'restore files')
            self.assertEqual(order['reels'][0],'backup plan')
            run(self.p,['backup plan','restore files'],public=True)
            self.assertEqual(scan.call_args.kwargs['ordered']['tiktok'][0],'backup plan')
        self.vote(0,'reset',None)
        self.assertEqual(self.query()['priority'],0.5)

    def test_one_creator_cannot_steer_search(self):
        for row in self.rows:
            row['url']=row['url'].replace('@'+row['creator'],'@solo')
            row['creator']='solo'
        save(self.p/'search-results.json',self.rows)
        run(self.p,scope='solo')
        for i in range(3):
            self.vote(i,'no','Different audience',scope='solo')
        queries=read(self.root/'reviews'/'solo'/'report.json')['selection']['queries']
        self.assertTrue(all(q['priority']==0.5 for q in queries))
        self.assertEqual(self.data()['decisions'],{})

    def test_independent_inputs_and_no_cross_channel_signal(self):
        self.vote(0,cue='deleted draft')
        packet=read(self.root/'blind-review.json')
        self.assertEqual(set(packet['candidates'][0]),{'key','excerpt'})
        self.assertEqual(set(packet['examples'][0]),{'channel','decision','reason','excerpt'})
        excerpts={r['key']:r['excerpt'] for r in packet['candidates']}
        votes=self.data()['decisions']
        self.assertEqual(blind_rank(dict(reversed(list(excerpts.items()))),votes),self.data()['queue'])
        self.assertEqual(blind_rank({'reels:abcde':'deleted draft'},votes)[0]['fit'],'unseen')
        self.assertEqual(blind_rank({'tiktok:123':'undeleted draft'},votes)[0]['fit'],'unseen')

    def test_multi_term_research_and_empty_results(self):
        self.vote(0)
        run(self.p,['deleted draft','RESTORE files','other phrase'])
        rows={q['term']:q for q in self.data()['queries'] if q['platform']=='tiktok'}
        self.assertEqual(rows['restore files']['yes'],1)
        self.assertEqual(rows['deleted draft']['yes'],1)
        self.assertEqual(rows['other phrase']['matched'],0)
        self.assertIsNone(rows['other phrase']['rate'])
        run(self.p,['other phrase'])
        with self.assertRaises(ValueError):
            self.vote(0)

    def test_invalid_review_never_changes_history(self):
        before=(self.root/'memory.json').read_bytes()
        for kwargs in [dict(reason=' '),dict(reason='x'*501),dict(decision='save'),dict(public=True),
                       dict(cue='unrelated'),dict(scope='../escape'),dict(scope='other')]:
            with self.assertRaises(ValueError):
                self.vote(1,**kwargs)
        self.assertEqual(before,(self.root/'memory.json').read_bytes())

    def test_workspace_identity_and_links(self):
        state=read(self.root/'memory.json')
        save(self.root/'memory.json', dict(state,profile=dict(name='Unrelated',market='GB')))
        with self.assertRaises(ValueError):
            run(self.p)
        target=self.root/'memory.json'
        target.unlink()
        target.symlink_to(self.p/'product.json')
        with self.assertRaises(ValueError):
            run(self.p)
