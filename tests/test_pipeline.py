"""Exercise the actual planner, brief compiler and calendar with fixture media."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from tests.jtbd_fixture import complete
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
        self.args = argparse.Namespace(plan_only=False,max_attempts=1,channel='tiktok',take='A')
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
        variant = next(v for v in read(brief)['items'][0]['variants'] if v['id']==args.variant)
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
            if not self.args.plan_only:
                with patch.object(self.args, 'plan_only', True):
                    preview = flow.run(self.product, self.args)
                complete(preview['jtbd_review']['path'])
            return flow.run(self.product,self.args)

    def test_sales_requires_current_job_review_before_any_voice_or_render(self):
        with patch.object(flow, 'narrate') as voice, patch.object(flow, 'build') as build:
            self.args.plan_only = True
            preview = flow.run(self.product, self.args)['jtbd_review']
            self.assertEqual(preview['status'], 'verify')
            self.args.plan_only = False
            with self.assertRaisesRegex(ValueError, 'JTBD'):
                flow.run(self.product, self.args)
            complete(preview['path'])
            self.args.channel = 'reels'
            with self.assertRaisesRegex(ValueError, 'JTBD'):
                flow.run(self.product, self.args)
            voice.assert_not_called()
            build.assert_not_called()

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

    def automatic(self, scores, proposals):
        from contextlib import nullcontext
        from unittest.mock import Mock
        self.args.max_attempts=3
        evaluate=self.evaluate
        def grade(folder, product):
            self.value=scores.pop(0)
            return evaluate(folder,product)
        editor=Mock(side_effect=proposals)
        with patch.object(flow.revise,'local_model',return_value=nullcontext(('test',editor))), \
             patch.object(self,'evaluate',grade):
            result=self.execute()
        return result,editor

    def test_automatic_revision_passes_once(self):
        result,editor=self.automatic([7,8],[{'cta':'Share a proof with your client.', 'url':'invalid'}])
        self.assertEqual([h['score'] for h in result['attempts']],[7,8])
        self.assertEqual(result['stopReason'],'passed')
        self.assertEqual(result['script']['cta'],'Share a proof with your client.')
        self.assertEqual(set(result['changes']),{'cta'})
        self.assertIn('click',editor.call_args.args[0]['feedback'])
        self.assertEqual(self.catalog(),[1,0])
        self.assertEqual(self.execute(),result)
        self.assertEqual(self.built,2)
        self.assertFalse((self.product/'pipeline.json').exists())
        self.assertEqual(self.catalog(),[1,0])

    def test_regression_limits_and_resume(self):
        result,editor=self.automatic([7,5,6],[{'action':'Open the history.'},{'cta':'Share a proof today.'}])
        self.assertEqual(editor.call_count,2)
        self.assertEqual(result['stage'],'held')
        self.assertEqual(result['stopReason'],'attempt_limit')
        self.assertEqual(result['score'],7)
        self.assertEqual(result['attempts'][2]['script']['action'],result['script']['action'])
        self.assertEqual(self.execute(),result)
        self.assertEqual(self.catalog(),[0,0])
        self.assertEqual(self.built,3)
        self.args.max_attempts=4
        self.value=8
        with patch.object(flow.revise,'propose',return_value=('test',{'cta':'Try sharing your proof.'})):
            extra=self.execute()
        self.assertEqual(self.built,4)
        self.assertEqual(extra['stopReason'],'passed')
        self.assertEqual(self.catalog(),[1,0])

    def test_no_new_content_no_rescore(self):
        result,editor=self.automatic([7],[{'cta':'SHARE your first proof!', 'action':'https://example.org',
                                          'result':'Free for 365 days.', 'hook':' ', 'passed':True}])
        self.assertEqual(result['stopReason'],'no_valid_edit')
        self.assertEqual(self.execute(),result)
        self.assertEqual(self.built,1)
        self.assertEqual(self.catalog(),[0,0])

    def test_technical_blocker_is_never_promoted(self):
        self.blockers=['missing audio']
        result,editor=self.automatic([10],[])
        self.assertEqual(result['stopReason'],'technical_blocker')
        self.assertFalse(editor.called)
        self.assertEqual(self.catalog(),[0,0])

    def test_historical_manifest_keeps_active_inputs(self):
        path=self.product/'pipeline.json'
        flow.write(path,{'destination':'first.test'})
        self.value=6
        first=self.execute()
        self.args.from_job=first['root']
        flow.write(path,{'destination':'second.test'})
        result,_=self.automatic([9],[{'hook':'Is the file approved?'}])
        self.assertEqual(result['score'],9)
        self.assertEqual(read(Path(result['job'])/'recipe.json')['url'],'first.test')
        self.assertEqual(read(path)['destination'],'second.test')
        self.args.take='B'
        with self.assertRaises(ValueError):self.execute()
        self.args.from_job='../example'
        with self.assertRaises(ValueError):self.execute()

    def test_only_weak_areas_are_rewritten(self):
        criteria={k:{'score':8} for k in [*RUBRIC,'pace','muted']}
        criteria['click']['score']=5
        self.assertEqual(flow.revise.targets(dict(criteria=criteria,blockers=[])),['cta'])
        self.assertEqual(flow.revise.targets(dict(criteria=criteria,
            blockers=['Слишком быстрые субтитры'])),list(flow.revise.FIELDS))

    def test_invalid_limits_before_initialization(self):
        for value in ('0','6','2.5','-1','003'):
            with tempfile.TemporaryDirectory() as tmp:
                cmd=['node',str(flow.ROOT/'smm.mjs'),'run','--max-attempts',value,
                     '--brief',str(self.product/'product.json'),'--slug','example','--plan-only']
                self.assertNotEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,0)
                self.assertFalse((Path(tmp)/'.smm-agent').exists())

    def test_resume_after_interrupted_revision_does_not_rewrite(self):
        render=self.render
        def interrupt(args,*,pipeline):
            if self.built:raise RuntimeError('encode failed')
            render(args,pipeline=pipeline)
        with patch.object(self,'render',interrupt),self.assertRaisesRegex(RuntimeError,'encode failed'):
            self.automatic([7],[{'hook':'Did your client sign off?'}])
        self.value=8
        with patch.object(flow.revise,'propose',side_effect=AssertionError('repeated model call')):
            result=self.execute()
        self.assertEqual(result['attempt'],2)
        self.assertEqual(result['script']['hook'],'Did your client sign off?')
        proposal=Path(result['attempts'][0]['job'])/'revision.json'
        flow.write(proposal,dict(read(proposal),changes={'hook':'Something else?'}))
        with self.assertRaisesRegex(ValueError,'revision checkpoint'):self.execute()

    def test_only_selected_opening_is_changed(self):
        self.args.take='B'
        self.args.channel='reels'
        result,_=self.automatic([6,9],[{'hook':'I sent the right version.'}])
        self.assertEqual(result['stage'],'review')
        self.assertEqual(result['script']['hook'],'I sent the right version.')
        hooks=[read(Path(h['job'])/'direction.json')[0]['hooks'] for h in result['attempts']]
        self.assertEqual(hooks[0][0],hooks[1][0])
        self.assertNotEqual(hooks[0][1],hooks[1][1])

    def test_caption_rewrite_cannot_skip_reaudit(self):
        original=self.evaluate
        def grade(folder, product):
            self.blockers=['Слишком быстрые субтитры'] if self.built==1 else []
            return original(folder,product)
        with patch.object(self,'evaluate',grade):
            outcome,editor=self.automatic([9,8],[{'result':'Approved.'}])
        self.assertEqual(outcome['stage'],'review')
        self.assertEqual(outcome['score'],8)
        self.assertEqual(outcome['attempt'],2)
        self.assertEqual(self.catalog(),[1,0])

    def test_low_click_only_changes_cta(self):
        original=self.evaluate
        def grade(folder, product):
            report=original(folder,product)
            if self.built==1:
                report['criteria']['click']['score']=7
                report.update(score=7.9,passed=False)
            return report
        with patch.object(self,'evaluate',grade):
            outcome,editor=self.automatic([8,8],[{'hook':'Ignore the audience.', 'cta':'Check the proof now.',
                                                 'media':'other', 'score':10}])
        self.assertEqual(editor.call_args.args[0]['editable'],['cta'])
        self.assertEqual(outcome['changes'],{'cta':'Check the proof now.'})
        self.assertEqual(outcome['attempt'],2)
        self.assertEqual(outcome['stage'],'review')

    def test_stalled_editor_uses_product_copy_once(self):
        flow.write(self.product/'pipeline.json',dict(keyword='design approval',
            example=dict(context='File',before='Draft',after='Final',action='Find the mark.',
                         result='I sent the final.',button='Check the version',cta='Open the file.')))
        result,editor=self.automatic([7,8],[{}])
        self.assertEqual(editor.call_count,1)
        self.assertEqual(result['attempt'],2)
        self.assertEqual(result['changes'],{'cta':'Check the version. Share your first proof.'})
        self.assertEqual(result,self.execute())
        self.assertEqual(self.built,2)
