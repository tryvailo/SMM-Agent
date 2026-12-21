"""No services or customer data. The sample preview is a separate CLI smoke test."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from production import pipeline as flow, editorial, audience
from production.build import read


class Editorial(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.home=self.root/'products'/'example'
        photos=self.home/'media/clock'
        photos.mkdir(parents=True)
        fixture=flow.ROOT/'examples/editorial'
        shutil.copyfile(fixture/'profile.json',self.home/'product.json')
        self.source=self.home/'archive.json'
        self.library=read(fixture/'archive.json')
        self.story=self.library['entries'][0]
        self.story.pop('sample')
        self.args=argparse.Namespace(mode='editorial',topic='harbour clock',channel='reels',
                                     plan_only=True,take='A',max_attempts=3,from_job=None)
        for n,f in enumerate(self.story['facts']):
            Image.new('RGB',(320,240),(30,80+n*20,80)).save(self.home/'media'/f['photo'])
        self.save()

    def save(self):
        flow.write(self.source,self.library)

    def run_job(self):
        return flow.run(self.home,self.args)

    def test_archive_only_and_snapshot(self):
        flow.write(self.home/'pipeline.json',{'avatar':'missing.mp4'})
        start=self.run_job()
        job=Path(start['job'])
        self.assertEqual(start,self.run_job())
        self.assertFalse((job/'pipeline.json').exists())
        item=read(job/'production/briefs.json')['items'][0]
        self.assertIn('folio 12',Path(start['brief']).read_text())
        self.assertNotIn('attributed sales',Path(start['brief']).read_text())
        self.assertEqual(item['channel'],'reels')
        self.assertEqual(len(item['archive']),3)
        self.assertEqual(len(item['variants']),2)
        self.assertEqual(item['variants'][0]['blocks'][2]['spoken'],self.story['facts'][1]['text'])
        self.assertFalse((job/'encoded').exists())
        self.assertEqual(len(list((job/'media').iterdir())),3)
        self.story['facts'][0]['credit']='Updated credit'
        self.save()
        self.assertNotEqual(self.run_job()['job'],start['job'])
        self.args.from_job=job.name
        with self.assertRaises(ValueError):self.run_job()

    def test_read_through_uses_both_complete_scripts(self):
        result=self.run_job()
        brief=Path(result['brief']).read_text()
        for code,hook in zip('AB',self.story['hooks']):
            script=' '.join([hook,*(f['text'] for f in self.story['facts']),self.story['closing'][0]])
            self.assertIn(script,brief)
            self.assertEqual(result['scripts'][code],script)
        Path(result['brief']).write_text('Previous preview')
        self.assertEqual(self.run_job()['scripts'],result['scripts'])
        self.assertEqual(Path(result['brief']).read_text(),'Previous preview')

    def test_revision_order_follows_story_even_with_reordered_keys(self):
        job=Path(self.run_job()['job'])
        story=read(job/'inputs.json')['story']
        chosen={k:v[0] for k,v in reversed(list(editorial.options(story).items()))}
        editorial.plan(job,self.args,chosen,flow.write)
        shots=read(job/'recipe.json')['scenes']
        self.assertEqual([s['role'] for s in shots],list(editorial.options(story)))

    def test_voice_preview_and_paid_binding(self):
        local=self.run_job()
        self.args.voice_provider='local'
        self.assertEqual(local,self.run_job())
        self.args.voice_provider='openai'
        with patch.object(flow.narration,'remote') as remote:
            cedar=self.run_job()
            self.assertNotEqual(local['job'],cedar['job'])
            self.assertEqual(cedar['narration']['voice'],'cedar')
            self.args.voice='marin'
            marin=self.run_job()
            self.assertNotEqual(cedar['job'],marin['job'])
            brief=Path(marin['job'])/'production/briefs.json'
            brief.write_text('{}')
            self.args.plan_only=False
            with self.assertRaisesRegex(ValueError,'unchanged planned brief'):self.run_job()
            remote.assert_not_called()

    def test_legacy_prompts_are_preview_only(self):
        for key in ('hooks','closing'):
            value=self.story.pop(key)
            self.save()
            self.args.plan_only=True
            self.assertEqual(self.run_job()['stage'],'planned')
            self.args.plan_only=False
            with self.assertRaisesRegex(ValueError,'before rendering'):self.run_job()
            self.story[key]=value

    def test_query_aliases_ids_ambiguity_and_absence(self):
        second=dict(self.story,id='harbour-99',title='The second clock')
        self.library['entries'].append(second)
        self.save()
        with self.assertRaisesRegex(ValueError,'Ambiguous'):self.run_job()
        self.args.topic='harbour-99'
        self.assertEqual(self.run_job()['entry'],'harbour-99')
        second['approved']=False
        self.save()
        self.args.topic='Портовые ЧАСЫ'
        self.assertEqual(self.run_job()['entry'],'harbour-17')
        self.args.topic='harbour unknown'
        with self.assertRaisesRegex(ValueError,'No approved'):self.run_job()

    def test_fail_closed(self):
        fact=self.story['facts'][0]
        for data,key,value in [(self.story,'product','Another brand'),(self.story,'approved',False),
                (fact,'source',''),(fact,'excerpt',''),(fact,'cleared','yes'),(fact,'photo','../product.json'),
                (fact,'photo','/tmp/clock.jpg'),(fact,'kind','unknown'),(fact,'photo','missing.jpg')]:
            original=data[key]
            data[key]=value
            self.save()
            with self.assertRaises(ValueError):self.run_job()
            data[key]=original
        (self.home/'media/link.png').symlink_to(self.home/'product.json')
        fact['photo']='link.png'
        self.save()
        with self.assertRaises(ValueError):self.run_job()

    def test_sqlite_selection_is_read_only(self):
        first=self.run_job()
        database=self.home/'archive.sqlite'
        db=sqlite3.connect(database)
        db.execute('CREATE TABLE smm_archive(record_json TEXT NOT NULL)')
        db.execute('INSERT INTO smm_archive VALUES (?)',(json.dumps(self.story),))
        db.commit()
        db.close()
        with self.assertRaisesRegex(ValueError,'exactly one'):self.run_job()
        self.source.unlink()
        before=flow.digest(database)
        self.assertEqual(self.run_job(),first)
        self.assertEqual(flow.digest(database),before)
        self.assertFalse((Path(first['job'])/'archive.sqlite').exists())

    def test_revisions_use_verified_lines_only(self):
        result=self.run_job()
        story=read(Path(result['job'])/'inputs.json')['story']
        original={k:v[0] for k,v in editorial.options(story).items()}
        best=dict(result,script=original)
        report=dict(criteria={'proof':dict(score=4)},blockers=[])
        update=editorial.revise(best,[best],report)
        self.assertEqual(update,{'fact1':story['facts'][0]['alternatives'][0]})
        report['blockers']=['bad audio']
        self.assertEqual(editorial.revise(best,[best],report),{})
        with self.assertRaisesRegex(ValueError,'Unapproved'):
            editorial.plan(Path(result['job']),self.args,dict(original,fact1='Invented.'),flow.write)

    def test_cli_default_reels_and_invalid_modes(self):
        fixture=flow.ROOT/'examples/editorial'
        cmd=['node',str(flow.ROOT/'smm.mjs')]
        def cli(*args):
            return subprocess.run(cmd+list(args),cwd=self.root,text=True,capture_output=True)
        r=cli('init','example',str(fixture/'profile.json'))
        self.assertEqual(r.returncode,0,r.stderr)
        product=Path(json.loads(r.stdout)['directory'])
        shutil.copytree(self.home/'media',product/'media',dirs_exist_ok=True)
        shutil.copyfile(fixture/'archive.json',product/'archive.json')
        for args in [[],['--mode','foo'],['--mode','editorial'],['--topic','port']]:
            self.assertNotEqual(cli('run','--plan-only',*args).returncode,0)
        args=['run','--mode','editorial','--topic','port history']
        draft=cli(*args,'--plan-only')
        self.assertEqual(draft.returncode,0,draft.stderr)
        job=Path(json.loads(draft.stdout)['job'])
        self.assertEqual(read(job/'inputs.json')['channel'],'reels')
        self.assertIn('planning only',cli(*args,'--voice-provider','local').stderr)

    @unittest.skipUnless(Path('/System/Library/Fonts/SFNS.ttf').exists(),'macOS compositor')
    def test_frame_and_storyboard(self):
        import numpy as np
        from production.engine.__main__ import plan
        from production.engine.picture import movie
        from production.engine.audio import SR
        draft=self.run_job()
        folder=Path(draft['job'])
        blocks,cfg=plan(read(folder/'production/briefs.json'),draft['variant'],read(folder/'recipe.json'))
        for block,shot in zip(blocks,cfg['scenes']):
            frame=next(movie([dict(block,start=0,end=.1)],dict(cfg,scenes=[shot]),
                             folder/'media',np.zeros(SR//10)))
            self.assertEqual(frame.size,(1080,1920))

    def test_end_to_end_gated_calendar_with_test_doubles(self):
        self.args.plan_only=False
        seen=[]
        def build(args,*,pipeline):
            folder=pipeline/'encoded'
            folder.mkdir()
            for k in ('video.mp4','subtitles.srt','voice.wav','cover.jpg'):
                (folder/k).write_bytes(b'fixture')
            brief=pipeline/'production/briefs.json'
            variant=read(brief)['items'][0]['variants'][0]
            flow.write(folder/'timeline.json',dict(mode='editorial',variant=args.variant,pipeline=pipeline.name,
               sha256=flow.digest(folder/'video.mp4'),brief_sha256=flow.digest(brief),
               recipe_sha256=flow.digest(args.recipe),scenes=variant['blocks'],frames=360,fps=30,width=1080,height=1920))
        def grade(data):
            seen.append(data['archive'])
            value=7 if len(seen)==1 else 9
            return {k:dict(score=value,note='test') for k in audience.RUBRIC}
        from contextlib import nullcontext
        with patch.object(flow,'narrate'),patch.object(flow,'build',build), \
             patch.object(audience,'inspect',side_effect=lambda *_:dict(sample={},automatic={
             k:dict(score=8,note='test') for k in ('muted','pace')},blockers=[],voiceMatch=[])), \
             patch.object(audience,'local_model',return_value=nullcontext(('fixture',grade))) as model:
            result=self.run_job()
            self.assertEqual(result,self.run_job())
            self.assertEqual(model.call_args.kwargs['system'],audience.EDITORIAL_PROMPT)
        self.assertEqual(len(seen),2)
        self.assertEqual(result['stage'],'review')
        self.assertEqual(len(result['attempts']),2)
        js="""import {catalog} from './calendar/calendar.mjs';
            import {report,loadResearch} from './calendar/research.mjs';
            const [root,job]=process.argv.slice(1);
            const list=catalog(root).items;
            if(list.length!==1 || list[0].basis?.mode!=='editorial')throw Error('catalog');
            const html=report(loadResearch(root+'/example',undefined,job),list[0].variant);
            if(!html.includes('folio 12'))throw Error('missing source');"""
        subprocess.run(['node','--input-type=module','-e',js,str(self.home.parent),result['bestJob']],
                       cwd=flow.ROOT,check=True)
