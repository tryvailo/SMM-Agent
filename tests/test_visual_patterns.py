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

    def test_sparse_samples_separate_from_timing_and_reach(self):
        self.rank(['a','b','c','d','e'])
        for i in (1,2,3,4):
            (self.base/f'signals/{i}.json').unlink()
        notes = {str(i):dict(platform='tiktok', creator=a, kind='demo', visual=True,
                             scene='<script>', times=[.1, .3]) for i,a in enumerate('abcde')}
        notes['2']['creator']='other'
        notes['3']['visual']=False
        notes['4']['times']=[]
        self.write('hook-audit.json',dict(records=notes))
        result,path=patterns.snapshot(self.root)
        group=result['channels']['tiktok']
        self.assertEqual(group['frame_count'],20)
        self.assertEqual(group['all']['authors'],1)
        self.assertEqual(group['visual_authors'],3)
        self.assertEqual(group['format_authors'],{'demo':3})
        self.assertEqual(group['sampled_times'],2)
        self.assertEqual([r['scope'] for r in group['partial']],['sampled','fragment'])
        self.assertEqual(storyboard.direct(result,entry())['policy'],'defaults')
        self.assertNotIn('<script>',(path/'patterns.html').read_text())

    def test_high_rate_grid_and_nonoverlapping_phases(self):
        from production import frames
        import numpy as np
        images=np.zeros((32,480,270,3),dtype=np.uint8)
        images[4:,0:160,180:270]=255
        stats=frames.measure(images,8)
        d=patterns.describe(dict(scan(),seconds=4,frames=32,fps=8,ocr=[],**stats))
        windows=d['windows']
        self.assertEqual(windows['first_second']['active_zone'],'top-right')
        self.assertEqual(windows['first_second']['peak_at'],.5)
        self.assertIsNone(windows['hook']['active_zone'])
        self.assertNotIn('body',windows)
        self.assertEqual(sum(w['samples'] for w in windows.values()),31)
        with self.assertRaises(ValueError):
            patterns.describe(dict(scan(),activity_3x3=[[1]*9]))

    def test_mid_clip_and_short_opening(self):
        d=patterns.describe(dict(scan(),seconds=10,frames=40,delta=[0]*40))
        self.assertEqual(d['windows']['body']['end'],7)
        self.assertEqual(d['windows']['close']['start'],7)
        s=patterns.describe(dict(scan(),seconds=.25,frames=1,ocr=[],delta=[0],change_seconds=[]))
        self.assertIsNone(s['windows']['first_second']['motion'])

    def test_controlled_visual_alternatives(self):
        from campaign.concepts import treatment
        report,_=patterns.snapshot(self.root)
        board=storyboard.direct(report,entry(),timed=True)
        original=deepcopy(board)
        light=treatment(board,'paper')
        dark=treatment(board,'spotlight')
        self.assertEqual(board,original)
        self.assertNotEqual(light['shots'][0]['presenter'],dark['shots'][0]['presenter'])
        for a,b,c in zip(original['shots'],light['shots'],dark['shots']):
            for field in ['start','end','headline','role','evidence','destination']:
                self.assertEqual(a[field],b[field])
                self.assertEqual(a[field],c[field])
        with self.assertRaises(ValueError):
            treatment(board,'../escape')

    def test_comparison_pass_tie_and_blockers(self):
        from campaign.concepts import rank
        from campaign.concept_page import render
        def audit(quality,click,blocked=False):
            return dict(score=quality,passed=quality>=8,blockers=['bad'] if blocked else [],
                        criteria={'click':dict(score=click,note='<script>')})
        reports=dict(control=audit(9,7),paper=audit(9,9,True),spotlight=audit(7.9,10))
        self.assertEqual(rank(reports)['status'],'held')
        reports['paper']=audit(8,8)
        result=rank(reports)
        self.assertEqual(result['winner'],'paper')
        self.assertNotIn('<p><script>',render(result))
        reports['spotlight']=audit(8,8)
        self.assertEqual(rank(reports)['status'],'tie')
        self.assertIsNone(rank(reports)['winner'])
        reports['spotlight']=audit(8,9)
        self.assertEqual(rank(reports)['winner'],'spotlight')

    def test_comparison_rejects_path_traversal_and_missing_cuts(self):
        from campaign.concepts import source_cut, finish
        with self.assertRaises(ValueError):
            source_cut(self.root,'launch','../escape')
        with self.assertRaises(ValueError):
            finish(self.root,self.root,{},'test','hash',{})

    def test_comparison_verifies_real_inputs_before_selecting(self):
        from campaign import concepts
        from campaign.scripts import checksum
        from production import audience
        reports={}
        for name in ('control','paper','spotlight'):
            folder=self.root/name
            folder.mkdir()
            for file in ('voice.wav','subtitles.srt','video.mp4'):
                (folder/file).write_bytes(name.encode() if file=='video.mp4' else b'fixed')
            self.write(name+'/timeline.json',dict(frames=10,scenes=[{'start':0}],
                                                  sha256=checksum(folder/'video.mp4')))
            grade=9 if name=='paper' else 8
            criteria={k:dict(score=grade,note='test') for k in (*audience.RUBRIC,'pace','muted')}
            hashes={p.name:checksum(p) for p in folder.iterdir()}
            hashes['product.json']=checksum(self.root/'product.json')
            reports[name]=dict(mode='sales',model='local',version=audience.VERSION,score=grade,
                               hashes=hashes,criteria=criteria,passed=True,blockers=[])
        def finish():
            return concepts.finish(self.root,self.root,reports,'source','stream',{'patterns':'id'})
        with patch.object(concepts,'audio_hash',return_value='stream'), patch.object(
                concepts,'pixel_check',return_value=dict(windows={'first_second':{'motion':.01}},frames=8,fps=8)):
            result=finish()
            self.assertEqual(result['winner'],'paper')
            self.assertFalse(result['published'])
            self.assertIn('Selected for owner review',(self.root/'index.html').read_text())
            with patch.object(concepts,'audio_hash',return_value='replacement'):
                with self.assertRaisesRegex(ValueError,'timing and audio'):
                    finish()
            (self.root/'paper/voice.wav').write_bytes(b'replaced')
            with self.assertRaisesRegex(ValueError,'input changed'):
                finish()
