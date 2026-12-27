"""Local regressions for interval integrity, source attribution and comparison scope."""
import json
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

from production import tracking, parakeet, transcribe
from trends import media_signals as cues, clip_review, story_pairs as stories


def box(x=0.2,kind='panel',ratio=.45):
    return dict(kind=kind,ratio=ratio,box=[x,.32,.2,.31],confidence=.9)


def row(key,text,start=1,**kwargs):
    return dict(id=key,text=text,start=start,end=start,**kwargs)


class TrackTests(unittest.TestCase):
    def test_link_once_across_short_gap_and_reset_at_cut(self):
        seq=[[box(.2),box(.205),box(.55,'person')] for _ in range(9)]
        seq[2]=[]
        tracks=tracking.link(seq,[1.25])
        self.assertEqual(len(tracks),4)
        self.assertTrue(all(len(t['path'])==4 for t in tracks))
        self.assertTrue(all(t['end']<1.25 or t['start']>=1.25 for t in tracks))
        self.assertEqual({t['kind'] for t in tracks},{'portrait','person'})

    def test_no_identity_after_long_gap_or_jump(self):
        seq=[[box()]]*3+[[]]*5+[[box()]]*3+[[box(.7)]]*3
        self.assertEqual(len(tracking.link(seq,[])),3)

    def test_shapes_alone_do_not_label_phone(self):
        with patch.object(tracking.frames,'sample',return_value=(1,np.zeros((4,480,270,3),dtype='uint8'))):
            data=dict(status='ok',frames=[[box()]]*4)
            a=tracking.describe(None,data,[],[row('V1','A window',0)])
            self.assertEqual(a['tracks'][0]['role'],'portrait')
            b=tracking.describe(None,data,[],[row('V1','A smartphone',0)])
            self.assertEqual(b['tracks'][0]['role'],'phone_candidate')
            self.assertEqual(b['tracks'][0]['control_hits'],0)
            self.assertIn('phone_candidate',str(cues.motion_context(dict(tracking=b))))

    def test_no_anchor_across_cut(self):
        seq=dict(status='ok',frames=[[box(kind='person')]]*3)
        m=tracking.describe(None,seq,[.75],[row('V1','A person',.75)])
        self.assertEqual(m['tracks'][0]['anchors'],[])


class AudioTests(unittest.TestCase):
    def test_two_ticks_keep_words_one_phrase_and_larger_overlap_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'speech.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(bytes(64000))
            words=[dict(text='One.',start=.2,end=.68),dict(text='Two',start=.52,end=1)]
            out=parakeet.phrases(words,2,path)
            self.assertEqual(len(out),1)
            self.assertEqual(out[0]['words'],words)
            self.assertEqual(out[0]['max_overlap_ms'],160)
            with patch.object(transcribe,'decode',return_value=(out,'parakeet')) as decode:
                actual=transcribe.speech(path,2,[dict(codec_type='audio')],'en','auto',None,path.parent,('cli','model'))
                self.assertEqual(decode.call_count,1)
                self.assertEqual(actual['warnings'],['overlap_kept'])
            for w in [dict(words[1],start=.519),dict(words[1],end=.66)]:
                with self.assertRaises(ValueError):
                    parakeet.phrases([words[0],w],2,path)


class Signals(unittest.TestCase):
    def test_interface_not_a_viewer_prompt_but_split_caption_is(self):
        rows=[row('O1','Try it out: Create your first file',box=[.2,.5,.6,.04]),
              row('O2','Get Yours',box=[.35,.85,.3,.04]),
              row('O3','Today',box=[.4,.9,.2,.04])]
        cues.classify(rows,[],[])
        self.assertEqual(rows[0]['role'],'interface')
        self.assertEqual(cues.calls(rows),[dict(action='purchase',start=1,refs=['O2','O3'])])

    def test_decor_and_ui_stay_out_of_writer(self):
        rows=[row('O1','Decoration',role='background'),row('O2','Open',role='interface'),
              row('O3','Main title',role='overlay')]
        sample,_=clip_review.timeline(dict(partial=False,evidence=rows,duration=5),'en')
        self.assertEqual(sample['evidence'],[['O3',1,'Main title']])

    def test_discount_and_code_link_only_in_time(self):
        rows=[row('S1','Use my code for 20% off'),row('O1','FX20'),row('O2','OLD30',6),
              row('S2',"It's linked to my bio.",6),row('S3',"Don't subscribe.",8)]
        items=cues.calls(rows)
        self.assertEqual([a['action'] for a in items],['offer','link'])
        self.assertEqual(items[0]['refs'],['S1','O1'])

    def test_same_text_in_two_positions(self):
        lines=[dict(zone='middle',text='Save',confidence=.87,box=[x,.5,.2,.03]) for x in (.1,.6)]
        self.assertEqual(len(transcribe.merge_lines([(0,lines)])),2)

    def test_no_archive_only_mentions_and_no_alias_as_literal(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp).resolve()
            (d/'production').mkdir()
            (d/'production/brand-aliases.json').write_text(json.dumps({'Demo':dict(aliases=['Dimo'])}))
            src=dict(brand='Demo')
            self.assertEqual(cues.brands([],{},src,d),[])
            self.assertEqual(cues.brands([row('V1','Demo')],{},src,d),[])
            res=cues.brands([row('S1','Dimo')],{},src,d)[0]
            self.assertEqual((res['aliases'],res['status']),(['S1'],'candidate'))
            res=cues.brands([row('O1','Demo')],{},src,d)[0]
            self.assertEqual(res['status'],'literal')


class PairTests(unittest.TestCase):
    def clip(self,code,views):
        return dict(post='tiktok:'+code,digest=code,creator='a',latest=views,
                    placement='unknown',views72=None,
                    events=stories.signature(dict(evidence=[
                        row('V1','Laptop on a desk',0),row('V2','video call',2),
                        row('V3','Chair',5,wide_text='A couch and a phone')])))

    def test_gap_is_not_a_matched_comparison(self):
        a,b=self.clip('1',100),self.clip('2',20)
        pair=stories.compare(a,b)
        self.assertEqual((pair['measure'],pair['ratio']),('latest',5))
        self.assertIn('rest',pair['events'])
        a.update(placement='organic',views72=5)
        b.update(placement='organic',views72=10)
        self.assertEqual(stories.compare(a,b)['higher'],b['post'])
        b.update(creator='b')
        self.assertEqual(stories.compare(a,b)['measure'],'latest')
        self.assertTrue(stories.compare(a,dict(b,latest=100))['tie'])
        self.assertIsNone(stories.compare(a,dict(b,latest=0))['ratio'])

    def test_duplicates_reverse_order_and_cross_platform(self):
        a,b=self.clip('1',100),self.clip('2',20)
        self.assertIsNone(stories.compare(a,a))
        self.assertIsNone(stories.compare(a,dict(b,post='reels:2')))
        for r in b['events'].values():
            r['time']=5-r['time']
        self.assertIsNone(stories.compare(a,b))


class SectionTests(unittest.TestCase):
    def test_distinct_sections_and_abstention(self):
        from trends.breakdown import review_schema,unpack,validate,SECTIONS
        schema=review_schema(dict(opening=True,evidence=[['V1',0,'Desk'],['V2',4,'Laptop']]))
        self.assertEqual(set(schema['required']),set(SECTIONS)|{'device'})
        answer={key:dict(text='',refs=[]) for key in SECTIONS}
        answer.update(device=None,structure=dict(text='A laptop on the desk.',refs=['V1','V2']))
        self.assertEqual(validate(unpack(answer),{'V1','V2'})[1],[dict(kind='structure',text='A laptop on the desk.',refs=['V1','V2'])])
        answer['structure']['refs']=['V3']
        with self.assertRaises(ValueError):
            validate(unpack(answer),{'V1','V2'})

    def test_reject_unknown_video_and_partial(self):
        from campaign.scripts import fingerprint
        from trends.storage import save
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            profile=dict(name='Test',market='US')
            save(folder/'product.json',profile)
            root=folder/'trends/analysis'
            root.mkdir(parents=True)
            with self.assertRaises(ValueError):
                stories.run(folder,['tiktok:12345'])
            obj=dict(product='Test',market='US',post='tiktok:12345',partial=True)
            key=fingerprint(obj)
            (root/key).mkdir()
            save(root/key/'analysis.json',obj)
            save(root/key/'index.html','')
            save(root/'tiktok-12345.json',dict(report=key,post=obj['post']))
            self.assertEqual(stories.run(folder,[obj['post']])['clips'],0)


class EvidenceTests(unittest.TestCase):
    def test_attention_is_not_observable_from_positions(self):
        rows=[row('V1','A person',0),row('V2','A person on a sofa and a phone',2)]
        track=dict(role='person',anchors=['V1','V2'],span=2,start=0,end=2,
                   path=[[0,[0,0,.5,.75]],[2,[0,0,.4,.5]]])
        data=dict(partial=False,duration=3,evidence=rows,tracking=dict(tracks=[track]))
        sample,_=clip_review.timeline(data,'en')
        self.assertEqual(sample['required_refs_if_answering']['structure'],['V1','V2'])
        self.assertEqual(sample['required_refs_if_answering']['hook'],['V1'])
        items=[dict(kind='hypothesis',text='A person watches a call.',refs=['V1','V2'])]
        rejected=clip_review.check(items,sample,data)[1]
        self.assertEqual(rejected[0]['reason'],'inferred_attention')
        from trends.breakdown_page import review_notes
        report=dict(ai=dict(excluded=rejected))
        self.assertIn('куда он смотрит',list(review_notes(report))[-1])
        items[0]['text']='A person on a sofa and a phone are visible.'
        self.assertEqual(len(clip_review.check(items,sample,data)[0]),1)

    def test_discount_does_not_attach_interface_codes_or_leak_to_link(self):
        rows=[row('S1','Use this code linked in my bio.'),
              row('O1','CD20',role='overlay'),row('O2','AAA11',role='interface')]
        self.assertEqual([a['refs'] for a in cues.calls(rows)],[['S1','O1'],['S1']])
