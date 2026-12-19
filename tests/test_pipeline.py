"""Exercise the actual planner, brief compiler and calendar with fixture media."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from production import pipeline as flow
from production.audience import RUBRIC, digest
from production.build import read


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.product = Path(tmp.name)/'products'/'example'
        self.product.mkdir(parents=True)
        self.args = argparse.Namespace(plan_only=False,channel='tiktok',take='A')
        p = read(flow.ROOT/'examples/quickstart/product.json')
        p.pop('demo')
        flow.write(self.product/'product.json',p)
        self.value = 8
        self.blockers = []
        self.built = 0

    def render(self,args,*,pipeline):
        self.built += 1
        folder = pipeline/'encoded'
        folder.mkdir()
        for name in ('video.mp4','cover.jpg','voice.wav','subtitles.srt'):
            (folder/name).write_bytes(b'fixture')
        brief = pipeline/'production/briefs.json'
        variant = read(brief)['items'][0]['variants'][0]
        flow.write(folder/'timeline.json',dict(pipeline=pipeline.name,variant=args.variant,
            sha256=digest(folder/'video.mp4'),brief_sha256=digest(brief),recipe_sha256=digest(args.recipe),
            width=1080,height=1920,frames=360,fps=30,scenes=variant['blocks']))

    def evaluate(self,folder,product):
        parts = [folder/name for name in ('video.mp4','voice.wav','subtitles.srt','timeline.json')]
        parts.append(product/'product.json')
        return dict(version=1,hashes={p.name:digest(p) for p in parts},model='test',score=self.value,
            criteria={k:dict(score=self.value,note='fixture') for k in [*RUBRIC,'muted','pace']},
            blockers=self.blockers,passed=self.value>=8 and not self.blockers)

    def catalog(self):
        script = """import {catalog} from './calendar/calendar.mjs';
          const data=catalog(process.argv[1]);
          console.log(JSON.stringify([data.items.length,data.held.length]));"""
        return json.loads(subprocess.check_output(['node','--input-type=module','-e',script,
            str(self.product.parent)],cwd=flow.ROOT))

    def execute(self):
        with patch.object(flow,'build',self.render),patch.object(flow,'narrate'),patch.object(flow,'evaluate',self.evaluate):
            return flow.run(self.product,self.args)

    def test_resume_and_no_duplicate_review(self):
        self.args.plan_only=True
        preview=self.execute()
        self.assertEqual(preview['stage'],'planned')
        self.assertEqual(self.built,0)
        self.args.plan_only=False
        with patch.object(self,'evaluate',side_effect=RuntimeError('model down')):
            with self.assertRaises(RuntimeError):self.execute()
        self.assertEqual(self.catalog(),[0,0])
        result=self.execute()
        self.assertEqual(result,self.execute())
        self.assertEqual(result['stage'],'review')
        self.assertEqual(self.catalog(),[1,0])
        self.assertEqual(self.built,1)
        (Path(result['video']).parent/'voice.wav').write_bytes(b'changed')
        self.assertEqual(self.catalog(),[0,1])
        with self.assertRaises(ValueError):self.execute()

    def test_held_is_private(self):
        self.value=7
        result=self.execute()
        self.assertEqual(result['stage'],'held')
        self.assertEqual(self.catalog(),[0,0])
        self.assertEqual(result,self.execute())
        self.value=10
        self.blockers=['blocked']
        flow.write(self.product/'pipeline.json',{'destination':'example.test'})
        blocked=self.execute()
        self.assertNotEqual(blocked['job'],result['job'])
        self.assertEqual(blocked['stage'],'held')
        self.assertEqual(self.catalog(),[0,0])

    def test_brief_binding_and_independent_week(self):
        production=self.product/'production'
        production.mkdir()
        flow.write(production/'briefs.json',{'items':[]})
        previous=digest(production/'briefs.json')
        result=self.execute()
        self.assertEqual(digest(production/'briefs.json'),previous)
        self.assertEqual(self.catalog(),[1,0])
        flow.write(Path(result['job'])/'production/briefs.json',{'items':[]})
        self.assertEqual(self.catalog(),[0,1])
        with self.assertRaises(ValueError):self.execute()

    def test_no_cross_product_asset(self):
        (self.product/'media').mkdir()
        flow.write(self.product/'pipeline.json',{'image':'../product.json'})
        with self.assertRaises(ValueError):self.execute()

    def test_wrong_product_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=['node',str(flow.ROOT/'smm.mjs'),'run','--slug','first','--brief',str(self.product/'product.json'),'--plan-only']
            a=subprocess.check_output(args,cwd=tmp)
            b=subprocess.check_output(args,cwd=tmp)
            self.assertEqual(json.loads(a),json.loads(b))
            flow.write(self.product/'product.json',{'name':'Another'})
            self.assertNotEqual(subprocess.run(args,cwd=tmp,capture_output=True).returncode,0)
            self.assertEqual(read(Path(tmp)/'.smm-agent/workspace.json')['brand'],'first')

    def test_plain_text_profile_only_accepts_editorial_fields(self):
        from contextlib import nullcontext
        draft=read(self.product/'product.json')
        text=self.product/'source.md'
        text.write_text(draft['name']+' helps teams review designs.')
        draft['media']='unexpected'
        draft['topics'][0]['file']='unexpected'
        with patch.object(flow,'local_model',return_value=nullcontext(('local',lambda _:draft))):
            profile=flow.extract(text)
            self.assertNotIn('media',profile)
            self.assertNotIn('file',profile['topics'][0])
            draft['name']='Another Company'
            with self.assertRaises(ValueError):flow.extract(text)

    def test_input_changes_during_audit_prevent_admission(self):
        evaluate=self.evaluate
        def changing(folder,product):
            report=evaluate(folder,product)
            flow.write(product/'pipeline.json',{'destination':'changed.test'})
            return report
        with patch.object(self,'evaluate',changing):
            with self.assertRaisesRegex(ValueError,'inputs changed'):self.execute()
        self.assertEqual(self.catalog(),[0,0])

    def test_plan_lock_and_tampered_checkpoint(self):
        import fcntl
        jobs=self.product/'jobs'
        jobs.mkdir()
        with (jobs/'run.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):self.execute()
        self.args.plan_only=True
        job=Path(self.execute()['job'])
        flow.write(job/'product.json',{'name':'Someone else'})
        with self.assertRaisesRegex(ValueError,'snapshot changed'):self.execute()

    def test_reels_and_b_are_independent(self):
        self.args.plan_only=True
        first=self.execute()
        self.args.channel='reels'
        self.args.take='B'
        second=self.execute()
        self.assertNotEqual(first['job'],second['job'])
        self.assertTrue(second['variant'].endswith('-B'))
        self.assertEqual(read(Path(second['job'])/'direction.json')[0]['channel'],'reels')

    @unittest.skipUnless(Path('/System/Library/Fonts/SFNS.ttf').exists(),'macOS compositor')
    def test_no_media_needed_for_new_brand(self):
        import numpy as np
        from production.engine.__main__ import plan
        from production.engine.picture import movie
        from production.engine.audio import SR
        self.args.plan_only=True
        result=self.execute()
        job=Path(result['job'])
        blocks,cfg=plan(read(job/'production/briefs.json'),result['variant'],read(job/'recipe.json'))
        for block,shot in zip(blocks,cfg['scenes']):
            frame=next(movie([dict(block,start=0,end=.1)],dict(cfg,scenes=[shot]),
                             job/'media',np.zeros(SR//10)))
            self.assertEqual(frame.size,(1080,1920))
            self.assertGreater(np.asarray(frame).std(),10)

    def test_market_keywords_and_observations_are_separate(self):
        self.args.plan_only=True
        p=read(self.product/'product.json')
        p['topics'].append(dict(p['topics'][0],keyword='version history'))
        flow.write(self.product/'product.json',p)
        path=self.product/'keyword-research.json'
        flow.write(path,dict(se='g_ca',metrics=[dict(keyword='version history',volume=900)]))
        first=read(Path(self.execute()['job'])/'evidence.json')
        self.assertEqual(first['keyword'],'design approval')
        flow.write(path,dict(se='g_us',metrics=[dict(keyword='version history',volume=900)]))
        second=read(Path(self.execute()['job'])/'evidence.json')
        self.assertEqual(second['keyword'],'version history')
        self.assertEqual(second['searchVolume'],900)
        self.assertIsNone(second['lift'])
        self.assertEqual(second['reviewedRefs'],[])
