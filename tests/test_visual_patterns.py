"""Offline visual evidence, direction and renderer boundaries."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from campaign import storyboard
from production import patterns, motion


def scan(n=0):
    return dict(seconds=5, fps=4, frames=20, sha256=f'{n:064x}', change_seconds=[1, 3],
                delta=[0] * 20, face_zones=['unknown', 'small-top-right'],
                ocr=[dict(t=0, words=3, zones=[2, 1, 0], brand_hits=[]),
                     dict(t=4, words=2, zones=[1, 1, 0], brand_hits=['sample'])])


def entry(channel='tiktok'):
    scenes = [dict(layout='message', headline='Check it'),
              dict(layout='evidence', headline='See it', capture='approved.mp4'),
              dict(layout='message', headline='Result', corrected=True),
              dict(layout='cta', headline='Try it')]
    blocks = [dict(start=i, end=i+1, track=t) for i,t in enumerate(('VO','CLIP','VO','VO'))]
    return (dict(slug='ad-01-'+channel), dict(id='cut', blocks=blocks), dict(presenter='local', scenes=scenes))


class Visuals(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root/'production'
        (self.base/'signals').mkdir(parents=True)
        (self.root/'trends').mkdir()
        self.write('product.json', {'name':'Sample'})

    def write(self, path, data):
        (self.root/path).write_text(json.dumps(data))

    def rank(self, authors):
        rows = [dict(id=str(i), creator=a, views=100000) for i,a in enumerate(authors)]
        self.write('production/ranking.json', dict(ranking=dict(tiktok=rows, instagram=[])))
        for i in range(len(rows)):
            self.write(f'production/signals/{i}.json', scan(i))

    def test_timing_provenance_and_ocr_are_separate(self):
        s = scan()
        note = dict(source='local review', sha256=s['sha256'], proof=2, camera='fixed')
        d = patterns.describe(s, note)
        self.assertEqual(d['segments'], [1,2,2])
        self.assertEqual((d['first_brand_text'], d['opening_words'], d['text_zone']), (4,3,'top'))
        self.assertEqual(d['reviewed']['proof'], 2)
        self.assertNotIn('cta', d['reviewed'])
        self.assertEqual(d['face_mode'], 'small-top-right')
        for changes in (dict(sha256=''), dict(proof=6), dict(camera='invalid'), dict(source='')):
            with self.assertRaises(ValueError):
                patterns.describe(s, {**note, **changes})

    def test_invalid_and_nonfinite_scans(self):
        for changes in (dict(change_seconds=[2,1]), dict(delta=[]), dict(change_seconds=[1,1]),
                        dict(fps=float('nan')), dict(face_zones=['bad']), dict(sha256='x')):
            with self.assertRaises(ValueError):
                patterns.describe({**scan(), **changes})

    def test_duplicate_missing_or_linked_clip(self):
        self.rank(['A','B','C'])
        self.write('production/signals/1.json', scan(0))
        last = self.base/'signals/2.json'
        last.unlink()
        report = patterns.analyze(self.root)
        self.assertEqual([s['reason'] for s in report['skipped']], ['duplicate_footage','missing_scan'])
        last.symlink_to(self.base/'signals/0.json')
        with self.assertRaises(ValueError):
            patterns.analyze(self.root)

    def test_one_vote_per_creator_and_no_channel_leak(self):
        self.rank(['A','@a','a','B','C'])
        for n in [3,4]:
            self.write(f'production/signals/{n}.json', dict(scan(n), change_seconds=[]))
        report, _ = patterns.snapshot(self.root)
        group = report['channels']['tiktok']['all']
        self.assertEqual((group['authors'], group['median_segment']), (3,5))
        self.assertEqual(report['channels']['tiktok']['outliers']['clips'], 0)
        source = entry()
        original = deepcopy(source)
        board = storyboard.direct(report, source, timed=True)
        self.assertEqual(source, original)
        self.assertEqual([s['role'] for s in board['shots']], ['hook','replay','outcome','invitation'])
        hook = board['shots'][0]
        self.assertEqual((hook['camera'],hook['presenter']), ('hold','corner'))
        self.assertEqual(board['shots'][1]['evidence'], 'approved.mp4')
        other = storyboard.direct(report, entry('reels'))
        self.assertEqual((other['policy'],other['references']), ('defaults',[]))

    def test_matched_views_need_independent_comparison(self):
        self.rank('ABCDEFG')
        rows = [dict(id=str(i), creator=a, platform='tiktok', confidence='matched_72h',
                     metric='views', score=dict(ratio=2 if i<3 else 1)) for i,a in enumerate('ABCDEFG')]
        rows[5]['confidence'] = 'screen'
        rows[6]['metric'] = 'comments'
        def choose():
            self.write('trends/report.json', dict(product='Sample', rows=rows))
            return storyboard.direct(patterns.snapshot(self.root)[0], entry())
        self.assertEqual(choose()['pool'], 'all')
        rows[5]['confidence'] = 'matched_72h'
        self.assertEqual(choose()['references'], ['0','1','2'])
        self.write('trends/report.json', dict(product='Other', rows=rows))
        with self.assertRaises(ValueError):
            patterns.analyze(self.root)

    def test_estimate_without_research_or_speech(self):
        result = storyboard.preview(self.root, self.root, 'pack', [entry()])
        self.assertFalse(result['published'])
        board = json.loads(Path(result['storyboard']).read_text())['boards'][0]
        self.assertEqual((board['timing'],board['policy']), ('estimate','defaults'))
        self.assertFalse(list(self.root.rglob('*.mp4')))

    def test_local_scan_is_pinned(self):
        self.rank('A')
        (self.root/'0.mp4').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Clip changed'):
            patterns.scan_media(self.root, self.root)

    def test_no_remote_browser_fallback(self):
        with patch.dict('os.environ', {'SMM_CHROME':'https://invalid.example/'}):
            with self.assertRaises(ValueError):
                motion.check_runtime()

    def test_private_report_escapes_creator_names(self):
        self.rank(['<script>alert(1)</script>'])
        _, folder = patterns.snapshot(self.root)
        page = (folder/'patterns.html').read_text()
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('2 changes', page)
