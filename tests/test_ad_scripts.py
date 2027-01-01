import json
from pathlib import Path
import tempfile
import unittest
from tests.jtbd_fixture import reviewed
import wave
from zipfile import ZipFile

from campaign.__main__ import run
from trends.__main__ import save
from trends.collect import read


class Scripts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.media = self.folder/'media'
        self.media.mkdir()
        topic = dict(keyword='restore',pain='Lost your edit?',proof='Use the history panel',
                     action='Pick the saved version.',result='The paragraph is back.')
        self.profile = dict(name='Studio',market='GB',language='en',audience='Designers',
                            cta='Try it.',topics=[topic])
        save(self.folder/'product.json',self.profile)
        self.rows = [dict(topic='restore',angle=angle,format='product_demo')
                     for angle in ('Where did the file go?', 'Lost your text?', 'No proof?')]
        self.source = self.folder/'input.json'

    def plan(self, count=3):
        data = dict(product='Studio',goal='installs',content_type='advertising',formats=['product_demo'],
                    cta='Install Studio.',videos=count,assignments=self.rows[:count],
                    primary_kpi='First launch',platforms=['tiktok','instagram'])
        save(self.source,data)
        first = run(self.folder,'plan','sale',self.source)
        self.home = Path(first['request']).parent
        with self.assertRaisesRegex(ValueError,'shortlisted'):
            self.draft([1])
        ratings = read(Path(first['review_template']))
        for card in ratings['cards']:
            card.update(jtbd=reviewed(), verified=card['slot']!=3,support='Sample project',improvement='Show detail')
            card['ratings']={k:[10,'Visible'] for k in card['ratings']}
        save(self.home/'ad-review.json',ratings)
        self.output = run(self.folder,'plan','sale')
        self.path = self.home/'script-copy.json'
        self.copy = read(Path(self.output['script_template']))
        for card in self.copy['cards']:
            for name,opening in card['openings'].items():
                opening.update(shot='Show the blank page',rationale='Test <script> vs result')
                opening['hooks'][1]='Watch the edit return.' if name=='tiktok' else 'One missing line.'
            for key,line in dict(action='Open the panel.',proof='This is the saved text.',result='Text restored.').items():
                card[key].update(shot='Show '+key,line=line)

    def draft(self, slots, channel=None):
        return run(self.folder,'scripts','sale',slot=slots,channel=channel)

    def test_revoked_switching_evidence_stops_an_existing_script_package(self):
        from campaign.render import select
        cfg = self.production()
        args = (self.folder, 'sale', cfg['package'], [2], 'reels', 'B')
        _, _, batch = select(*args)
        self.assertEqual(batch[0][0]['jtbd'], reviewed())
        path = self.home/'ad-review.json'
        cards = read(path)
        cards['cards'][1]['jtbd']['interchangeable'] = True
        save(path, cards)
        with self.assertRaisesRegex(ValueError, 'No current plan'):
            select(*args)
        run(self.folder, 'plan', 'sale')
        with self.assertRaisesRegex(ValueError, 'not shortlisted'):
            select(*args)

    def test_direct_profile_script_and_locked_campaign_cta(self):
        self.plan(1)
        result = self.draft([1],'instagram')
        first, = read(Path(result['briefs']))['items']
        self.assertEqual(first['copy_source'],'profile')
        self.assertEqual(first['hooks'],[self.rows[0]['angle'],'Lost your edit?'])
        self.assertEqual(first['variants'][0]['blocks'][-1]['spoken'],'Install Studio.')
        self.assertEqual(first['scenes'][2][-1],'NAT')
        self.assertFalse(result['production_allowed'])

    def test_complaint_needs_specific_copy_and_stays_out_of_voice(self):
        issue = dict(source='feedback #15', date='2025-05-01', problem='Missing <revision>',
                     scope='One historical report', consequence='Redo client work')
        self.rows[0]['complaint'] = issue
        self.plan(1)
        self.assertEqual(self.draft([1], 'instagram')['status'], 'needs_copy')
        save(self.path, self.copy)
        result = self.draft([1], 'instagram')
        self.assertIn('Missing &lt;revision&gt;', Path(result['report']).read_text())
        with ZipFile(result['kit']) as kit:
            item, = json.loads(kit.read('briefs.json'))['items']
            self.assertEqual(item['complaint'], issue)
            for cut in item['variants']:
                self.assertNotIn(b'feedback #15', kit.read(cut['id'] + '.txt'))

    def test_batch_is_scoped_and_reproducible(self):
        self.plan()
        self.assertEqual(self.draft([2,1])['status'],'needs_copy')
        for slots,c in [([],None),([1,1],None),([1,3],None),([99],None),([1],'other')]:
            with self.assertRaises(ValueError):
                self.draft(slots,c)
        self.assertFalse((self.home/'scripts').exists())
        save(self.path,self.copy)
        result = self.draft([2,1])
        self.assertEqual(result,self.draft([2,1]))
        self.assertEqual(len(result['scripts']),4)
        self.assertNotIn('<script>',Path(result['report']).read_text())
        with ZipFile(result['kit']) as kit:
            self.assertIsNone(kit.testzip())
            self.assertEqual(len(kit.namelist()),19)
            items = json.loads(kit.read('briefs.json'))['items']
            self.assertEqual([s['slot'] for s in items],[2,2,1,1])
            for s in items:
                a,b=s['variants']
                self.assertNotEqual(a['blocks'][0]['spoken'],b['blocks'][0]['spoken'])
                self.assertEqual(a['blocks'][1:],b['blocks'][1:])
                self.assertLessEqual(a['blocks'][0]['end'],3)
                self.assertLessEqual(a['blocks'][-1]['end'],30)
                self.assertTrue(kit.read(a['id']+'.txt').endswith(b'Install Studio.\n'))
        for path in ('direction.json','production','jobs','renders'):
            self.assertFalse((self.folder/path).exists())
        Path(result['kit']).write_bytes(b'edited')
        with self.assertRaisesRegex(ValueError,'changed'):
            self.draft([2,1])

    def test_block_invalid_copy_and_old_plan(self):
        self.plan()
        card = self.copy['cards'][0]
        for bad in [dict(product='Another'),dict(cards=[card,card]),dict(cards=[dict(card,key='expired')]),
                    dict(cards=[dict(card,assets=['../product.json'])]),dict(cards=[dict(card,cta='Buy')])]:
            save(self.path,dict(self.copy,**bad))
            with self.assertRaises(ValueError):
                self.draft([1])
        for hooks in [['Wait!','wait.'],['Same','Same'],[' '.join(['a']*9),'Second']]:
            card['openings']['reels']['hooks']=hooks
            save(self.path,self.copy)
            with self.assertRaisesRegex(ValueError,'hooks'):
                self.draft([1])
        self.assertEqual(len(self.draft([1],'tiktok')['scripts']),1)
        review = read(self.home/'ad-review.json')
        review['cards'][0]['verified']=False
        save(self.home/'ad-review.json',review)
        with self.assertRaisesRegex(ValueError,'No current plan'):
            self.draft([1])

    def production(self):
        self.plan()
        save(self.path,self.copy)
        output=self.draft([2,1])
        common=dict(headline='Restore files',label='Demo',lines=['Saved'],button='Open')
        scenes=[dict(common,layout='message') for _ in range(4)]+[dict(common,layout='cta')]
        cfg=dict(package=output['package'],product='Studio',descriptor='Editor',destination='Download',
                 disclosure='AI voice',stories={'ad-02-reels':dict(scenes=scenes)})
        save(self.home/'ad-production.json',cfg)
        return cfg

    def review_fixture(self, click=8):
        from campaign.render import select
        from campaign.scripts import checksum,fingerprint
        from production import audience
        base=self.folder
        self.folder=base/'products'/'studio'
        self.folder.mkdir(parents=True)
        self.media.rename(self.folder/'media')
        self.media=self.folder/'media'
        (base/'product.json').rename(self.folder/'product.json')
        cfg=self.production()
        home,data,batch=select(self.folder,'sale',cfg['package'],[2],'reels','B')
        item,variant,layout=batch[0]
        video=b'campaign fixture'
        from hashlib import sha256
        digest=sha256(video).hexdigest()
        origin=dict(campaign='sale',package=cfg['package'],revision=data['revision'],
                    variant=variant['id'],voice='af_heart',layout=layout,script=variant)
        source=variant['id']+'-'+fingerprint([origin,digest])
        path=home/'cuts'/source
        path.mkdir(parents=True)
        save(path/'inputs.json',origin)
        save(path/'timeline.json',dict(variant=variant['id'],package=cfg['package'],sha256=digest,
             brief_sha256=checksum(home/'scripts'/cfg['package']/'briefs.json'),frames=300,
             width=1080,height=1920,fps=30,scenes=variant['blocks']))
        (path/'video.mp4').write_bytes(video)
        for name in ('voice.wav','cover.jpg','subtitles.srt'):
            (path/name).write_bytes(b'fixture')
        criteria={k:dict(score=click if k=='click' else 9,note='fixture') for k in (*audience.RUBRIC,'pace','muted')}
        score,passed=audience.score(criteria,[])
        save(path/'audience.json',dict(version=audience.VERSION,mode='sales',model='fixture',criteria=criteria,
             score=score,passed=passed,blockers=[],hashes={p.name:checksum(p) for p in audience.evidence_files(path,self.folder)}))
        return path

    def test_ad_placement_calendar_and_attribution(self):
        import subprocess
        from campaign.review import submit
        from ops.__main__ import cuts
        path=self.review_fixture()
        self.assertFalse(cuts(self.folder)['cuts'])
        save(self.folder/'metrics.json',dict(destination='https://studio.example/install',channels=['tiktok','instagram']))
        result=submit(self.folder,'sale',path.name)
        self.assertEqual(result,submit(self.folder,'sale',path.name))
        self.assertEqual(result['platform'],'instagram')
        self.assertIn(result['code'],result['link'])
        self.assertIsNone(result['post'])
        self.assertFalse((self.folder/'renders').exists())
        item,=cuts(self.folder)['cuts']
        self.assertEqual(item['campaign']['package'],result['package'])
        self.assertEqual(item['campaign']['source'],path.name)
        self.assertEqual(item['campaign']['click'],8)
        # Query the actual calendar and enforce the channel at the server boundary.
        script="""
        import {Board} from './calendar/calendar.mjs';
        import assert from 'node:assert/strict';
        const [root,brand,code,mode]=process.argv.slice(1);
        const b=new Board(root+'/calendar.sqlite',root,{view(){return {}}});
        const v=b.view().items.find(x=>x.brand===brand);
        if (mode==='again') {
          assert.equal(v.status,'approved');
          assert.equal(v.placement.code,code);
          b.db.close();
          process.exit(0);
        }
        assert.equal(v.status,'review');
        assert.equal(v.placement.code,code);
        assert.equal(v.cta,'Install Studio.');
        const plan={id:v.id,action:'save',version:0,local:'2099-05-20T10:00',zone:'UTC',text:'Test',mode:'automatic'};
        await assert.rejects(b.act({...plan,platform:'tiktok'}), /площадк/);
        await b.act({...plan,platform:'instagram'});
        await b.act({id:v.id,action:'approve',version:1});
        assert.equal(b.view().items.find(x=>x.brand===brand).slots.instagram.status,'local');
        b.db.close();
        """
        board=['node','--input-type=module','-e',script,self.folder.parent,self.folder.name,result['code']]
        subprocess.run(board,check=True)
        self.assertEqual(result,submit(self.folder,'sale',path.name))
        self.assertEqual(read(self.folder/'metrics/summary.json')['history'],[])
        self.assertFalse((self.folder/'metrics/monitor.json').exists())
        subprocess.run(board+['again'],check=True)
        def metrics(*args):
            subprocess.run(['python3','-B','-m','ops',self.folder,*args],check=True,capture_output=True)
            return read(self.folder/'metrics/summary.json')
        code=result['code']
        events=self.folder/'metrics/events.csv'
        paid=f'p,paid,2025-01-03T10:00:00Z,{code},order,1500,GBP\n'
        events.write_text(events.read_text()+paid+paid)
        data=metrics('status')
        self.assertEqual(data['unassigned'],{'unpublished':1})
        self.assertEqual(len(data['campaigns']),1)
        data=metrics('post',code,'example','2025-01-01T12:00:00Z','--views','500')
        self.assertEqual((data['attributed'],data['net']),(1,{'GBP':1500}))
        self.assertEqual(data['campaigns'][0]['campaign']['name'],'sale')
        self.assertIn('placement-'+code,(self.folder/'metrics/index.html').read_text())
        events.write_text(events.read_text()+'r,refund,2025-01-05T10:00:00Z,,order,1500,GBP\n')
        data=metrics('repeat',item['run'],'second')
        self.assertEqual(data['attributed'],0)
        self.assertEqual([x['platform'] for x in data['campaigns']],['instagram']*2)
        self.assertEqual(len(cuts(self.folder)['cuts']),1)
        self.assertEqual(submit(self.folder,'sale',path.name)['post'],'example')
        for target in [path/'cover.jpg',path/'inputs.json',path/'voice.wav',path/'audience.json',
                       self.home/'scripts'/result['package']/'briefs.json']:
            before=target.read_bytes()
            target.write_bytes(before+b' ')
            self.assertFalse(cuts(self.folder)['cuts'])
            target.write_bytes(before)
        self.assertEqual(len(cuts(self.folder)['cuts']),1)

    def test_campaign_report_failure_rolls_back_review(self):
        from unittest.mock import patch
        from campaign.review import submit
        from ops.__main__ import cuts
        path=self.review_fixture()
        with patch('ops.page.render',side_effect=OSError('Report unavailable')):
            with self.assertRaisesRegex(OSError,'Report unavailable'):
                submit(self.folder,'sale',path.name)
        self.assertEqual(cuts(self.folder)['cuts'],[])
        self.assertFalse((self.folder/'metrics/summary.json').exists())
        self.assertEqual(submit(self.folder,'sale',path.name)['status'],'registered')

    def test_held_or_unverified_ad_never_registers(self):
        from campaign.review import submit
        path=self.review_fixture(7)
        for source in (path.name,'../'+path.name,'control'):
            with self.assertRaises(ValueError):
                submit(self.folder,'sale',source)
        self.assertFalse((self.folder/'metrics').exists())

    def test_ad_review_rechecks_current_script_and_channel_config(self):
        from campaign.review import submit
        from ops.__main__ import cuts
        path=self.review_fixture()
        save(self.folder/'metrics.json',dict(channels=['tiktok']))
        with self.assertRaisesRegex(ValueError,'disabled'):
            submit(self.folder,'sale',path.name)
        self.assertEqual(cuts(self.folder)['cuts'],[])
        save(self.folder/'metrics.json',{})
        self.copy['cards'][1]['proof']['line']='Changed text.'
        save(self.path,self.copy)
        with self.assertRaisesRegex(ValueError,'Stale'):
            submit(self.folder,'sale',path.name)
        self.assertEqual(cuts(self.folder)['cuts'],[])

    def test_campaign_render_requires_current_draft_and_exact_variant(self):
        from campaign.render import select
        cfg=self.production()
        def batch(slots,channel='reels'):
            return select(self.folder,'sale',cfg['package'],slots,channel,'B')[2]
        item,variant,layout=batch([2])[0]
        self.assertEqual(item['slot'],2)
        self.assertEqual(variant['id'],'ad-02-reels-B')
        self.assertEqual(variant['blocks'][0]['spoken'],'One missing line.')
        self.assertEqual(variant['blocks'][-1]['spoken'],'Install Studio.')
        self.assertNotIn('performance',layout)
        for slots,channel in [([1,2],'reels'),([2,2],'reels'),([2],'tiktok'),([3],'reels')]:
            with self.assertRaises(ValueError):
                batch(slots,channel)
        self.copy['cards'][1]['proof']['line']='A different result.'
        save(self.path,self.copy)
        with self.assertRaisesRegex(ValueError,'Stale'):
            batch([2])
        self.assertFalse((self.home/'cuts').exists())

    def test_cut_runs_local_voice_and_audit_without_calendar_admission(self):
        from campaign.render import select,make_cut
        from unittest.mock import patch
        from production.engine.audio import wav,SR
        import numpy as np

        def synthesize(tasks,root):
            for task in tasks:
                wav(task['output'],.12*np.sin(np.arange(SR)*.05))

        def encode(blocks,cfg,assets,sound,job,out,*,compositor):
            self.assertTrue((out/'voice.wav').exists())
            self.assertEqual(blocks[-1]['spoken'],'Install Studio.')
            self.assertEqual(blocks[-1]['end']*30,round(blocks[-1]['end']*30))
            self.assertEqual(blocks[0]['spoken'],'One missing line.')
            (out/'video.mp4').write_bytes(b'test movie')

        cfg=self.production()
        home,data,batch=select(self.folder,'sale',cfg['package'],[2],'reels','B')
        with patch('campaign.render.synthesize',synthesize), patch('campaign.render.encode',encode), \
                patch('campaign.render.verify',return_value={}), \
                patch('campaign.render.audience.evaluate',return_value=dict(passed=False,blockers=[],score=7,
                    criteria={'click':dict(score=8,note='Clear')})):
            result=make_cut(self.folder,home,cfg['package'],data,batch[0],'af_heart')
        self.assertEqual(result['status'],'held')
        self.assertTrue(Path(result['audit']).is_file())
        self.assertFalse((self.folder/'renders').exists())
        self.assertFalse((self.folder/'production').exists())

    def test_experiment_stays_local_and_reuses_verified_cuts(self):
        from unittest.mock import patch
        from campaign import experiment, render
        from campaign.scripts import checksum
        from production import audience
        from production.engine.audio import wav,SR
        from shutil import copytree
        import numpy as np

        def speak(tasks, root):
            for task in tasks:
                wav(task['output'],.12*np.sin(np.arange(SR)*.05))

        def encode(blocks,cfg,assets,sound,job,out,**kwargs):
            (out/'video.mp4').write_bytes(str(blocks).encode())

        def evaluate(path,folder):
            files=[path/k for k in ('video.mp4','timeline.json','subtitles.srt','voice.wav')]+[folder/'product.json']
            return dict(hashes={p.name:checksum(p) for p in files},version=audience.VERSION,
                        model='local',mode='sales',score=8,passed=True,blockers=[],
                        criteria={k:dict(score=8,note='ok') for k in (*audience.RUBRIC,'muted','pace')})

        def visual(folder,root,cut,entry,timeline,board,audio):
            dest=copytree(cut,root/board['concept'])
            save(dest/'storyboard.json',board)

        cfg=self.production()
        cfg['destination']='studio.example'
        save(self.home/'ad-production.json',cfg)
        home,data,batch=render.select(self.folder,'sale',cfg['package'],[2],'reels','B')
        with patch('campaign.render.synthesize',speak), patch('campaign.render.encode',encode), \
             patch('campaign.render.verify',return_value={'frames':270,'fps':30}), \
             patch('campaign.render.audience.evaluate',evaluate),patch('production.motion.check_runtime'), \
             patch('campaign.concepts.render_one',side_effect=visual) as render_visual, \
             patch('campaign.concepts.audio_hash',return_value='fixed'):
            result=render.make_cut(self.folder,home,cfg['package'],data,batch[0],'af_heart')
            source=Path(result['video']).parent.name
            options=dict(source=source,closing=dict(action='Install Studio',benefit='Restore edits',
                                                   moment='before you send',spoken_destination='studio dot example'))
            def run_test(produce):
                return experiment.run(self.folder,'sale',source,options,produce)
            with self.assertRaisesRegex(ValueError,'Bind'):
                experiment.run(self.folder,'sale',source,dict(options,source='other'))
            plan=run_test(False)
            self.assertEqual(plan['combinations'],8)
            render_visual.assert_not_called()
            completed=run_test(True)
            self.assertEqual(completed['status'],'tie')
            self.assertFalse(completed['published'])
            self.assertTrue(Path(completed['preview']).is_file())
            with patch('campaign.experiment.copy_cut',side_effect=AssertionError):
                self.assertEqual(run_test(True),completed)
            render_visual.assert_called_once()
            (Path(plan['plan']).parent/'hook'/'video.mp4').write_bytes(b'stale')
            with self.assertRaisesRegex(ValueError,'incomparable'):
                run_test(True)

    def test_first_and_improved_cuts_with_passing_average_is_held_if_click_is_weak(self):
        from campaign.render import select,make_cut
        from unittest.mock import patch
        cfg=self.production()
        home,data,batch=select(self.folder,'sale',cfg['package'],[2],'reels','B')
        report=dict(passed=True,blockers=[],score=8.7,criteria={'click':dict(score=7,note='Unclear action')})
        def encode(*args,**kwargs):
            (args[-1]/'video.mp4').write_bytes(b'test movie')
        with patch('campaign.render.prepare'),patch('campaign.render.plan',return_value=([{'end':10}],{})), \
                patch('campaign.render.produce'),patch('campaign.render.encode',encode), \
                patch('campaign.render.verify',return_value={}),patch('campaign.render.audience.evaluate',return_value=report):
            first=make_cut(self.folder,home,cfg['package'],data,batch[0],'af_heart')
            self.assertEqual((first['status'],first['click']),('held',7))
            result=make_cut(self.folder,home,cfg['package'],data,batch[0],'af_heart',
                            revision=dict(source='original',strategy='action'))
        self.assertEqual((result['status'],result['click']),('held',7))
        self.assertEqual(read(Path(result['audit'])),report)
        self.assertFalse((self.folder/'renders').exists())

    def test_render_rejects_unsafe_or_unverified_layouts(self):
        from campaign.render import select
        cfg=self.production()
        scene=cfg['stories']['ad-02-reels']['scenes'][0]
        for key,value in [('product','Other'),('performance',{}),('presenter','../draft.mov')]:
            save(self.home/'ad-production.json',dict(cfg,**{key:value}))
            with self.assertRaises(ValueError):
                select(self.folder,'sale',cfg['package'],[2],'reels','A')
        for extra in [dict(voice_provider='openai'),dict(recording='wrong.wav'),dict(split=99),
                      dict(layout='evidence',image='unused.png'),dict(layout='cta')]:
            cfg['stories']['ad-02-reels']['scenes'][0]=dict(scene,**extra)
            save(self.home/'ad-production.json',cfg)
            with self.assertRaises(ValueError):
                select(self.folder,'sale',cfg['package'],[2],'reels','A')

    def test_excerpt_is_not_narrated_and_must_match_source(self):
        self.plan()
        card = self.copy['cards'][0]
        card['clip']=dict(wav='sample.wav',transcript='rows.json',row=0)
        with wave.open(str(self.media/'sample.wav'),'wb') as wav:
            wav.setparams((1,2,8000,0,'NONE','NONE'))
            wav.writeframes(bytes(32000))
        line = card['proof']['line']
        save(self.path,self.copy)
        for text,duration in [('Wrong line',2),(line,4)]:
            save(self.media/'rows.json',[dict(text=text,start=0,end=duration)])
            with self.assertRaises(ValueError):
                self.draft([1])
        save(self.media/'rows.json',[dict(text=line,start=0,end=2)])
        with ZipFile(self.draft([1],'reels')['kit']) as kit:
            self.assertIn(line.encode(),kit.read('ad-01-reels-A.srt'))
            self.assertNotIn(line.encode(),kit.read('ad-01-reels-A.txt'))
            self.assertNotIn('sample.wav',kit.namelist())
        (self.media/'alias').symlink_to(self.media/'sample.wav')
        card['clip']['wav']='alias'
        save(self.path,self.copy)
        with self.assertRaises(ValueError):
            self.draft([1])
