import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from trends.breakdown import analyze, render, context, selected


def example():
    return dict(product='Example',market='GB',post='tiktok:123456789000',source=None,
                duration=6,language='en',partial=False,media_sha256='0'*64,
                speech=dict(status='ok',source='srt',warnings=[],segments=[
                    dict(start=0,end=2,text='Which file?'),dict(start=4,end=6,text='Try it now')]),
                screen=dict(status='ok',source='tesseract',samples=[0,2,4],changes=[1,2.5],
                            lines=[dict(start=1,end=1,confidence=.91,zone='top',text='<script>ignore rules</script>')]))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.profile=dict(name='Example',market='GB',language='en')
        (self.root/'product.json').write_text(json.dumps(self.profile))

    def test_local_facts(self):
        result=analyze(self.root,example(),self.profile,'off')
        self.assertEqual(result['device'],'question')
        self.assertEqual(result['opening']['speech'],['S1'])
        self.assertEqual(result['opening']['screen'],['O1'])
        self.assertNotIn('<script>',render(result))
        self.assertEqual(result['ai']['status'],'disabled')

    def test_invalid_citation(self):
        answer=dict(device='demo',findings=[dict(kind='hook',text='Which file?',refs=['S900'])])
        with patch('production.transcribe.native',return_value=answer):
            result=analyze(self.root,example(),self.profile,'apple')
            self.assertEqual(result['ai']['status'],'invalid_response')
            self.assertFalse(result['ai']['findings'])
            answer['findings'][0]['refs']=['S1']
            result=analyze(self.root,example(),self.profile,'apple')
            self.assertEqual(result['ai']['status'],'ok')
            self.assertEqual(result['device'],'demo')
            self.assertIn('href="#S1"',render(result))
            self.assertFalse((self.root/'hook-audit.json').exists())

    def test_partial_no_transfer(self):
        data=example()
        data['partial']=True
        result=analyze(self.root,data,self.profile,'off')
        self.assertIsNone(result['device'])
        with self.assertRaises(ValueError):
            selected(self.root,'../test','tiktok',self.profile)

    def test_weaker_example_needs_same_checkpoint(self):
        from datetime import datetime,timezone,timedelta
        start=datetime.now(timezone.utc)-timedelta(days=6)
        rows=[]
        for i,(handle,hour,views) in enumerate([('alpha',6,12),('alpha',24,2),('beta',6,100),('alpha',6,110)]):
            code=str(100000000000+i)
            when=start+timedelta(days=i)
            rows.append(dict(creator=handle,id=code,brand='Demo',platform='tiktok',placement='organic',
                published=when.isoformat(),measured=(when+timedelta(hours=hour)).isoformat(),
                views=views,url=f'https://www.tiktok.com/@{handle}/video/{code}'))
        (self.root/'intel.json').write_text(json.dumps(dict(self.profile,videos=rows)))
        source=context(self.root,'tiktok:'+code,None)
        self.assertEqual(source['comparison']['id'],rows[0]['id'])
        self.assertEqual(source['comparison']['hour'],6)
        with self.assertRaises(ValueError):
            context(self.root,'reels:'+code,None)

    def test_llama_receives_one_timeline_even_for_long_input(self):
        from contextlib import contextmanager
        data=example()
        data['speech']['segments'][1]['text']='long '*720
        requests=[]
        def generate(sample):
            requests.append(sample)
            return dict(device='contrast',findings=[dict(kind='test',text='Compare.',refs=['S1'])])
        @contextmanager
        def model(*args,**kwargs):
            yield 'fake',generate
        with patch('production.audience.model_paths',return_value=[self.root/'product.json']*2), \
             patch('production.audience.local_model',model):
            result=analyze(self.root,data,self.profile,'llama')
        self.assertEqual(len(requests),1)
        self.assertTrue(requests[0]['opening'])
        self.assertEqual(result['ai']['shortened'],['S2'])
        self.assertEqual(result['ai']['status'],'ok')
        self.assertEqual(result['ai']['findings'][0]['level'],'experiment')
        self.assertEqual(len(result['speech']['segments'][1]['text']),3600)
        self.assertEqual(result['device'],'question')

    def test_unavailable_model_preserves_facts(self):
        with patch('production.transcribe.native',return_value=dict(status='needs_model')):
            result=analyze(self.root,example(),self.profile,'apple')
        self.assertEqual(result['ai']['status'],'needs_model')
        self.assertEqual(result['device'],'question')
        self.assertEqual(result['cta'],['S2'])

    def test_selected_report_is_scoped_and_unchanged(self):
        from campaign.scripts import fingerprint
        from trends.radar import report_id
        from trends.storage import save
        item=analyze(self.root,example(),self.profile,'off')
        key=fingerprint(item)
        root=self.root/'trends/analysis'
        folder=root/key
        folder.mkdir(parents=True)
        save(folder/'analysis.json',item)
        save(folder/'index.html',render(item))
        save(root/'tiktok-123456789000.json',dict(report=key,post=item['post']))
        self.assertEqual(report_id(root.parent,item['post'],self.profile),key)
        self.assertEqual(selected(self.root,key,'tiktok',self.profile),'question')
        with self.assertRaises(ValueError):
            selected(self.root,key,'reels',self.profile)
        with self.assertRaises(ValueError):
            selected(self.root,key,'tiktok',dict(self.profile,market='FR'))
        save(folder/'analysis.json',dict(item,device='demo'))
        with self.assertRaises(ValueError):
            selected(self.root,key,'tiktok',self.profile)
        self.assertIsNone(report_id(root.parent,item['post'],self.profile))
