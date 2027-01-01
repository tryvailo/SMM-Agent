import contextlib
from datetime import datetime,timedelta,timezone
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
from tests.jtbd_fixture import complete
from unittest.mock import patch

from ops import feedback,schedule,studio
from ops.studio import read,store


class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name).resolve()/'products/test'
        self.f=self.p/'metrics'
        self.f.mkdir(parents=True)
        (self.p/'recipes').mkdir()
        profile=dict(name='Product',market='GB',cta='Start now')
        store(self.p/'product.json',profile)
        now=datetime.now(timezone.utc)
        start=now.date()+timedelta(days=4)
        items=[]
        for n in range(7):
            day=(start+timedelta(days=n)).isoformat()
            slug='clip'+str(n)
            items.append(dict(slug=slug,date=day,name=slug,keyword=slug,refs=[slug],hooks=['Question?'],
                variants=[dict(id=slug+'-A',blocks=[dict(spoken='Question?'),dict(spoken='Body')])],
                slots=[dict(platform=net,local=day+'T15:00') for net in ('instagram','tiktok')]))
        self.week=items[0]['date']
        self.file=self.p/'production/weeks'/(self.week+'.json')
        self.file.parent.mkdir(parents=True)
        store(self.file,dict(name='Product',week=self.week,zone='UTC',items=items))
        self.db=sqlite3.connect(self.f/'metrics.sqlite')
        self.addCleanup(self.db.close)
        feedback.schema(self.db)
        self.rules=self.p/'autoproduction.json'
        store(self.rules,dict(enabled=True,stories=['clip0','clip1'],assets=[]))
        def beats(end):
            return [dict(seconds=2,action='Show',overlay='Result',spoken=t) for t in ('@hook',end)]
        for slug in ['clip0','clip1']:
            store(self.p/'recipes'/(slug+'.json'),dict(scenes=[{},{}],
                scripts=dict(default=beats('@1'),experiment=beats('@cta'),sales=beats('New proof'))))
        self.source=feedback.capture(self.p,profile)[self.week]
        plan=feedback.decide(self.source,None,set(),{}, {},{},now,False)
        a,b=plan['rows'][:2]
        a['date'],b['date']=b['date'],a['date']
        a['slots'],b['slots']=b['slots'],a['slots']
        a['kind'],b['kind']='shift','experiment'
        plan['rows'][:2]=[b,a]
        self.plan=dict(plan,revision=7)
        self.report=dict(name='Product',market='GB',weeks={self.week:self.plan},paused=False,at=now.isoformat())
        self.sync()

    def sync(self):
        store(self.f/'feedback.json',self.report)

    def job(self,**kwargs):
        return studio.current(self.p,self.f,self.week,'clip1-A',**kwargs)

    def test_variants_use_only_local_templates(self):
        raw=self.file.read_bytes()
        self.plan['rows'][0]['hook']='Never use this'
        self.sync()
        a=self.job()
        self.assertEqual([x['spoken'] for x in a['blocks']],['Question?','Start now'])
        self.plan['rows'][0]['kind']='sales'
        self.sync()
        b=self.job()
        self.assertNotEqual(a['key'],b['key'])
        self.assertEqual(b['blocks'][1]['spoken'],'New proof')
        self.assertEqual(a['blocks'][1]['start'],2)
        self.assertEqual(raw,self.file.read_bytes())

    def test_cancel_superseded_before_publish(self):
        job=self.job()
        self.plan['revision']+=1
        self.sync()
        draft=self.f/'temp'
        draft.mkdir()
        with self.assertRaises(ValueError):studio.publish(self.p,self.f,job,draft,self.f/'final')
        self.assertFalse((self.f/'final').exists())
        self.assertFalse(self.db.execute('SELECT * FROM editorial_locks').fetchall())

    def test_locks_deadline_mismatch_pause(self):
        with self.assertRaises(ValueError):self.job(now=datetime.now(timezone.utc)+timedelta(days=4))
        for obj,key,bad in [(self.plan,'digest','old'),(self.report,'market','DE'),(self.report,'paused',True),
                            (self.plan['rows'][0],'locked','frozen'),(self.plan['rows'][0],'date','other')]:
            old=obj[key]
            obj[key]=bad
            self.sync()
            with self.assertRaises(ValueError):self.job()
            obj[key]=old

    def test_process_and_retry(self):
        def fake(args,job):
            draft=self.f/'temp'
            draft.mkdir()
            passed=job['variant']=='clip1-A'
            store(draft/'audience.json',dict(score=8 if passed else 7,passed=passed))
            studio.publish(self.p,self.f,job,draft,args.output/(job['variant']+'-'+job['key'][:20]))
        with patch('production.engine.__main__.build',side_effect=fake) as render,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.process(self.p,self.f),0)
            self.assertEqual(studio.process(self.p,self.f),0)
            self.assertEqual(render.call_count,2)
        jobs=read(self.f/'production.json')['jobs']
        self.assertEqual({j['status'] for j in jobs.values()},{'review','held'})
        self.assertEqual(len(self.db.execute('SELECT * FROM editorial_locks').fetchall()),2)

    def test_opt_in_and_missing_recipe(self):
        with patch('production.engine.__main__.build') as render,contextlib.redirect_stdout(io.StringIO()):
            store(self.rules,dict(enabled=False))
            studio.process(self.p,self.f)
            self.assertFalse((self.f/'production.json').exists())
            store(self.rules,dict(enabled=True,stories=[],assets=[]))
            studio.process(self.p,self.f)
            self.assertTrue(all(j['status']=='needs_recipe' for j in read(self.f/'production.json')['jobs'].values()))
            render.assert_not_called()

    def test_worker_isolation(self):
        root=self.p.parent.parent/'mirror'
        (root/'input').mkdir(parents=True)
        code=Path(__file__).resolve().parents[1]
        (self.p/'media').mkdir()
        (self.p/'media/private.wav').write_bytes(b'private')
        schedule.sync_studio(code,self.p,root)
        self.assertFalse((root/'products/test/media/private.wav').exists())
        self.assertTrue((root/'products/test/recipes/clip0.json').is_file())
        self.assertFalse((root/'products/test/metrics').exists())
        import subprocess, sys
        subprocess.run([sys.executable, '-I', '-B', '-c',
                        "import sys; sys.path.insert(0, '.'); from campaign.jtbd import production_review"],
                       cwd=root, check=True)
        store(self.rules,dict(enabled=True,stories=[],assets=['media/../product.json']))
        with self.assertRaises(ValueError):schedule.sync_studio(code,self.p,root)
        self.assertFalse(read(root/'input/autoproduction.json')['enabled'])

    def test_rework_preserves_prior_cut_and_cannot_replace_review(self):
        def fake(args,job):
            draft=self.f/'temp'
            draft.mkdir()
            passed=job['variant']=='clip1-A' or bool(job.get('rework'))
            (draft/'video.mp4').write_bytes(b'final')
            meta=dict(week=self.week,variant=job['variant'],production=job,
                      sha256=studio.sha(b'final'),recipe_sha256=job['recipe'])
            store(draft/'timeline.json',meta)
            hashes={name:studio.sha((draft/name).read_bytes()) for name in ('video.mp4','timeline.json')}
            store(draft/'audience.json',dict(score=8 if passed else 7,passed=passed,hashes=hashes))
            studio.publish(self.p,self.f,job,draft,args.output/(job['variant']+'-'+job['key'][:20]))
        with patch('production.engine.__main__.build',side_effect=fake),contextlib.redirect_stdout(io.StringIO()):
            studio.process(self.p,self.f)
            for row in self.plan['rows'][:2]:row['locked']='frozen'
            self.sync()
            jobs=read(self.f/'production.json')['jobs']
            previous=jobs[self.week+'/clip0-A']['run']
            with self.assertRaises(ValueError):
                studio.process(self.p,self.f,jobs[self.week+'/clip1-A']['run'])
            with self.assertRaises(ValueError):
                self.job(rework=jobs[self.week+'/clip1-A']['run'])
            path=self.p/'recipes/clip0.json'
            cfg=read(path)
            cfg['scripts']['default'][-1]['spoken']='Revised proof'
            store(path,cfg)
            self.assertEqual(studio.process(self.p,self.f,previous),0)
            after=read(self.f/'production.json')['jobs'][self.week+'/clip0-A']
            self.assertEqual(after['status'],'review')
            self.assertNotEqual(after['run'],previous)
            self.assertTrue((self.f/'produced'/previous/'video.mp4').is_file())
            with self.assertRaises(ValueError):studio.process(self.p,self.f,previous)

    def test_interrupted_evaluation_resumes_without_encode(self):
        from production import audience
        job=self.job()
        draft=studio.pending(self.f,job)
        draft.mkdir(parents=True)
        store(draft/'script.json',job)
        store(draft/'timeline.json',dict(production=job,week=self.week,variant=job['variant'],
            brief_sha256=job['brief'],recipe_sha256=job['recipe'],scenes=job['blocks']))
        self.plan['rows'][1]['locked']='frozen'
        self.sync()
        with patch('production.engine.__main__.build') as render,contextlib.redirect_stdout(io.StringIO()):
            with patch.object(audience,'evaluate',side_effect=RuntimeError()),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(studio.process(self.p,self.f),2)
            self.assertTrue(draft.exists())
            self.assertFalse(list((self.f/'produced').iterdir()))
            with patch.object(audience,'evaluate',return_value=dict(score=8,passed=True)):
                self.assertEqual(studio.process(self.p,self.f),0)
            self.assertFalse(draft.exists())
            self.assertEqual(len(list((self.f/'produced').iterdir())),1)
            render.assert_not_called()

    def test_build_annotations_do_not_mutate_job(self):
        from production.engine.__main__ import build
        from types import SimpleNamespace
        (self.p/'media').mkdir()
        cfg=self.p/'recipes/clip1.json'
        store(cfg,dict(read(cfg),media='media',scenes=[dict(kind='card'),dict(kind='card')]))
        job=self.job()
        original=self.job()
        args=SimpleNamespace(product=self.p,week=self.week,variant='clip1-A',recipe=None,
            output=self.f/'produced',supersedes=None)
        def voice(blocks,*args):
            blocks[0]['audio']=[0.1,1.8]
        def encode(*args):
            (args[-1]/'video.mp4').write_bytes(b'final')
        with patch('production.engine.__main__.produce',side_effect=voice), \
                patch('production.engine.__main__.encode',side_effect=encode), \
                patch('production.engine.__main__.verify',return_value={}), \
                patch('production.audience.evaluate',return_value=dict(score=8,passed=True)):
            with self.assertRaisesRegex(ValueError, 'JTBD'):
                build(args,job)
            path = next((self.p/'jtbd').glob('*.json'))
            complete(path)
            store(cfg, dict(read(cfg), jtbd_reviews={path.stem:read(path)}))
            path.unlink()
            job = self.job()
            original = self.job()
            build(args,job)
        self.assertEqual(job,original)
        self.assertTrue(list((self.f/'produced').glob('*/audience.json')))
