from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from trends.content import run
from trends.momentum import analyze, growth
from trends.scripts import acceptable, choose

NOW=datetime.now(timezone.utc).replace(microsecond=0)


class ContentEngine(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name).resolve()
        self.profile=dict(name='Desk',market='GB',language='en',audience='Designers',
            goal='Trials',cta='Try Desk.',competitors=['Other'],topics=[
                dict(keyword='version history',pain='Which file did you send?',
                     action='I open the history.',result='The approved file.',proof='Hold on the green check.')])
        self.write('product',self.profile)
        self.rows=[]
        self.notes={}

    def write(self,name,obj):
        (self.p/(name+'.json')).write_text(json.dumps(obj))

    def add(self,creator='alice',visual=True,placement='unknown',counts=(100,110,140)):
        code=str(123456789012345+len(self.rows))
        for i,n in enumerate(counts):
            self.rows.append(dict(id=code,url=f'https://www.tiktok.com/@{creator}/video/{code}',creator=creator,
                platform='tiktok',brand='Other',views=n,published=(NOW-timedelta(days=1)).isoformat(),
                measured=(NOW-timedelta(hours=3-i)).isoformat(),placement=placement))
        self.notes[code]=dict(creator=creator,platform='tiktok',visual=visual,level='First frames',
             format='Quiz',kind='Question',scene='Two versions <script>unsafe()</script>')
        self.write('intel',dict(name='Desk',market='GB',videos=self.rows))
        self.write('hook-audit',dict(records=self.notes))

    def test_independent_creators_and_review_gate(self):
        self.add()
        self.add()
        self.add('bob',False)
        self.add('charlie',placement='paid')
        a=analyze(self.p,'tiktok',NOW)
        self.assertEqual(a['formats'][0]['status'],'lead')
        self.assertEqual(len(a['needs_review']),1)
        self.add('dee')
        g=analyze(self.p,'tiktok',NOW)['formats'][0]
        self.assertEqual(g['status'],'rising')
        self.assertEqual(g['supporters'],['alice','dee'])
        self.assertEqual(analyze(self.p,'reels',NOW)['formats'],[])

    def test_no_false_acceleration(self):
        self.add(counts=(1,51,55))
        self.add('bob',counts=(2,2,125))
        self.add('mark',counts=(10,9,100))
        self.assertEqual(analyze(self.p,'tiktok',NOW)['formats'],[])
        self.add('fresh')
        self.assertEqual(analyze(self.p,'tiktok',NOW+timedelta(days=2))['formats'],[])
        self.assertEqual(analyze(self.p,'tiktok',NOW+timedelta(days=10))['formats'],[])

    def test_intervals_and_sources(self):
        times=[NOW-timedelta(hours=h) for h in (7,3,1)]
        p=dict(start=NOW-timedelta(days=1),end=NOW-timedelta(days=1),imprecise=set(),
               samples={t:(n,'a') for t,n in zip(times,[100,120,140])})
        self.assertEqual(growth(p,NOW)['ratio'],2)
        p['samples'][times[-1]]=(140,'b')
        self.assertIsNone(growth(p,NOW))
        p['samples'][times[-1]]=(140,'a')
        p['imprecise'].add(times[0])
        self.assertIsNone(growth(p,NOW))

    def test_private_drafts_and_replay(self):
        self.add()
        self.add('bob')
        self.write('direction',[dict(hooks=['Original'])])
        old=(self.p/'direction.json').read_bytes()
        output=run(self.p)
        self.assertEqual(output,run(self.p))
        self.assertEqual(len(output['scripts']),3)
        self.assertEqual(len({tuple(r['hooks']) for r in output['scripts']}),3)
        self.assertEqual(output['rising'],1)
        self.assertNotIn('<script>',Path(output['report']).read_text())
        with ZipFile(output['kit']) as kit:
            self.assertEqual(len([n for n in kit.namelist() if n.endswith('.srt')]),6)
            for item in json.loads(kit.read('briefs.json'))['items']:
                self.assertEqual(item['status'],'draft')
                a,b=item['variants']
                self.assertEqual(a['blocks'][1:],b['blocks'][1:])
                self.assertEqual(a['blocks'][-1]['spoken'],self.profile['cta'])
        self.assertEqual((self.p/'direction.json').read_bytes(),old)
        self.assertFalse((self.p/'production').exists())

    def test_no_evidence_and_bad_input(self):
        result=run(self.p)
        self.assertTrue(all(r['evidence']=='original' for r in result['scripts']))
        with self.assertRaises(ValueError):
            run(self.p,keyword='unverified')
        self.write('product',dict(self.profile,editorialOnly=True))
        with self.assertRaises(ValueError):
            run(self.p)

    def test_copy_validation(self):
        plan=choose(self.profile,dict(formats=[]))[0]
        draft=dict(A='Wrong version?',B='Check before sending.',shot='Hold the cursor.',bridge='I check the label.')
        self.assertTrue(acceptable(draft,self.profile,plan,set()))
        for bad in ['Here is a link https://test.org','Other is bad.','I never miss a file.','a'*100]:
            self.assertFalse(acceptable(dict(draft,B=bad),self.profile,plan,set()))

    def test_local_scans_only_identify_structure(self):
        self.add(visual=False)
        self.add('bob',visual=False)
        d=self.p/'production/signals'
        d.mkdir(parents=True)
        for code in self.notes:
            (d/(code+'.json')).write_text(json.dumps(dict(ocr=[dict(t=1,words=14)],change_seconds=[3.5])))
        a=analyze(self.p,'tiktok',NOW)
        self.assertEqual(len(a['needs_review']),2)
        self.assertEqual(a['formats'][0]['status'],'rising')
        self.assertEqual(a['formats'][0]['evidence'],'structure')
        self.assertEqual(a['formats'][0]['format'],'Text-led opening')
        self.assertNotIn('unsafe',str(a))

    def test_audio_cue_and_original_profile(self):
        self.write('content-cues',{'version history':dict(task='send this draft',object='the label',
                   demo_audio='Listen to the approved clip.',tension='One file is out of date.')})
        out=run(self.p)
        with ZipFile(out['kit']) as kit:
            story=json.loads(kit.read('briefs.json'))['items'][0]
            self.assertIn('send this draft',story['hooks'][0])
            self.assertEqual([s[-1] for s in story['scenes']].count('NAT'),1)
            self.assertNotIn('Listen to',kit.read('concept-1-A.txt').decode())

    def test_clip_import_only_transfers_the_device(self):
        from campaign.scripts import fingerprint
        item=dict(product='Desk',market='GB',post='tiktok:1234567891234',partial=False,
                  device='list',ai=dict(findings=[dict(text='Competitor offer')]))
        key=fingerprint(item)
        folder=self.p/'trends'/'analysis'/key
        folder.mkdir(parents=True)
        (folder/'analysis.json').write_text(json.dumps(item))
        out=run(self.p,from_analysis=key)
        stories=json.loads(Path(out['report']).with_name('direction.json').read_text())
        self.assertEqual(stories[0]['device'],'list')
        self.assertEqual(len(set(s['device'] for s in stories)),3)
        self.assertTrue(all(len(s['hooks'])==2 and s['refs']==[] for s in stories))
        self.assertNotIn('Competitor offer',str(stories))
        self.assertFalse((self.p/'direction.json').exists())
