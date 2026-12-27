import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np
from production import opening_views
from trends import breakdown, clip_review, opening


def row(key, start, text, **attrs):
    return dict(dict(id=key,start=start,end=start,text=text),**attrs)


def evidence():
    return [
        row('V1',0,'A woman at a desk.'),
        row('O1',0,'stop writing notes',role='overlay',end=9),
        row('S1',.5,'I stopped. Later.',end=4,words=[
            dict(text='I',start=.5,end=1),dict(text='stopped.',start=1,end=3),
            dict(text='Later.',start=3,end=4)]),
        row('H1',1.5,'possible hand at middle center'),
        row('V2',2.75,'A person moves a hand.'),
        row('V3',3,'A phone.'),
        row('S2',3,'Later.',end=4)
    ]


def answer(**values):
    return dict(dict(first='V1',support=['S1'],technique='personal',
                     text='A woman at a desk describes a change.'),**values)


class OpeningTests(unittest.TestCase):
    def setUp(self):
        self.data=evidence()
        self.rows=opening.window(self.data,10)
        self.request=opening.request(self.rows,'en',10)

    def evaluate(self, **kw):
        return opening.evaluate(answer(**kw),self.request,self.rows,[])

    def test_strict_end_boundary_and_untouched_full_transcript(self):
        self.assertEqual([r['id'] for r in self.rows],['V1','O1','S1','H1','V2'])
        self.assertEqual(self.rows[2]['text'],'I stopped.')
        self.assertEqual(self.rows[2]['end'],3)
        self.assertEqual(len(self.rows[2]['words']),2)
        self.assertNotIn('Later',str(self.request))
        self.assertIn('Later',self.data[2]['text'])
        self.assertEqual(len(self.data[2]['words']),3)

    def test_untimed_straddling_phrase_and_quiet_speech_do_not_leak(self):
        rows=[row('S1',2,'Full phrase',end=3.1),row('S2',0,'Quiet',prominent=False),
              row('O1',0,'Settings',role='interface'),row('O2',0,'Noise',role='background')]
        self.assertEqual(opening.window(rows,6),[])
        self.assertEqual(opening.window([row('S1',0,'Hi',end=1)],1)[0]['text'],'Hi')

    def test_cut_off_short_fragment_does_not_compete_with_a_title(self):
        self.data[2]['words'][1]['text']='have'
        rows=opening.window(self.data,10)
        def ids(rows):
            return [r[0] for r in opening.request(rows,'en',10)['evidence']]
        self.assertNotIn('S1',ids(rows))
        self.assertIn('S1',ids([r for r in rows if r['id']!='O1']))
        self.assertIn('S1',ids(self.rows))
        self.assertEqual(rows[2]['text'],'I have')

    def test_schema_requires_explicit_first_frame_and_allows_abstention(self):
        fields=breakdown.review_schema(self.request)['properties']
        self.assertEqual(fields['first']['enum'],['V1',None])
        self.assertNotIn('V3',fields['support']['items']['enum'])
        self.assertEqual(self.evaluate(first=None,support=[],technique=None,text='')[1]['status'],
                         'abstained')
        self.assertIsNone(opening.request([], 'en',2))

    def test_cannot_supply_late_or_duplicate_sources(self):
        for values in (dict(first='V2'),dict(support=['V1']),dict(support=['V3']),
                       dict(support=['S2']),dict(support=['O1','O1']),dict(technique='sales')):
            with self.assertRaises(ValueError):
                self.evaluate(**values)
        bad=dict(kind='hook',text='A phone.',refs=['V1','V3'])
        sample,_=clip_review.timeline(dict(evidence=self.data,partial=False,duration=10),'en')
        self.assertEqual(clip_review.check([bad],sample,dict(evidence=self.data))[1][0]['reason'],
                         'not_opening')

    def test_words_and_objects_require_support_even_with_a_first_frame(self):
        for text,reason in [('A phone appears.','unsupported_object'),
                            ('The speaker says “Later.”','changed_quote'),
                            ('Save 33 minutes.','unsupported_number')]:
            self.assertEqual(self.evaluate(text=text)[1]['reason'],reason)
        self.assertEqual(self.evaluate(support=[])[1]['reason'],'missing_words')

    def test_hand_signals_not_substituted_for_initial_scene_or_ending(self):
        self.assertIsNone(opening.request([row('H1',0,'hand')],'en',1))
        data=dict(partial=False,duration=10,evidence=self.data)
        sample,_=clip_review.timeline(data,'en')
        self.assertEqual(sample['last_frames'],['V2','V3'])
        self.assertNotIn('H1',str(sample))
        self.assertEqual(self.evaluate(technique='gesture',support=['H1','V2'])[0]['refs'],
                         ['V1','H1','V2'])

    def test_deduplicate_overlays_and_bound_long_text(self):
        rows=[row('V1',0,'Start')]+[row('O'+str(i),0,'雪'*500,role='overlay') for i in range(100)]
        sample=opening.request(rows,'en',1)
        self.assertEqual(len(sample['evidence']),2)
        self.assertLess(len(sample['evidence'][1][2].encode()),190)

    def test_already_covered_endpoints_and_fallback(self):
        images=np.zeros((12,480,270,3),np.uint8)
        images[5:]=190
        result=opening_views.summarize(images,None)
        self.assertEqual(result['status'],'motion_only')
        self.assertEqual(result['scenes'][0]['start'],1.25)
        self.assertFalse(opening_views.summarize(images[:1],[])['scenes'])

    def test_hand_positions_are_observations_not_a_gesture(self):
        images=np.zeros((12,480,270,3),np.uint8)
        points=[[] for _ in range(12)]
        points[1]=[[.8,.2]]
        points[11]=[[.5,.9]]
        result=opening_views.summarize(images,points)
        self.assertEqual(result['hand_samples'],2)
        self.assertEqual([r['start'] for r in result['scenes']],[.25,2.75])
        self.assertIn('upper right',result['scenes'][0]['text'])

    def test_distinguish_mechanism_from_script_template(self):
        self.assertIsNone(opening.device('warning'))
        self.assertEqual(opening.device('contrast'),'contrast')

    def local(self, response, partial=False):
        calls=[]
        @contextmanager
        def model(folder,*,system,response_schema):
            def generate(sample):
                calls.append(sample)
                if not sample.get('hook_only'):
                    items=[] if partial else [dict(kind='hook',text='A desk.',refs=['V1'])]
                    return dict(device=None,findings=items+[dict(kind='test',text='Try another shot.',refs=['V1'])])
                self.assertEqual(system(sample),opening.RULES)
                if isinstance(response,Exception):
                    raise response
                return response
            yield 'test',generate
        with patch('production.audience.model_paths',return_value=[Path(__file__)]), \
             patch('production.audience.local_model',model):
            result=breakdown.assess(Path('.'),dict(partial=partial,evidence=self.data,duration=10,
                                      opening=dict(visual=['V1','V2'])), 'en', 'llama')
        return calls,result

    def test_only_the_hook_is_replaced(self):
        calls,result=self.local(answer())
        self.assertEqual(len(calls),2)
        self.assertEqual([f['kind'] for f in result['findings']],['hook','test'])
        self.assertEqual(result['opening_review']['technique'],'personal')
        self.assertEqual(result['findings'][0]['refs'],['V1','S1'])
        self.assertNotIn('Later',str(calls[1]))

    def test_failed_pass_preserves_clean_hook_and_remaining_review(self):
        for response in (TimeoutError(),{},answer(first='V3'),answer(text='A phone.')):
            calls,result=self.local(response)
            self.assertEqual(len(calls),2)
            self.assertEqual(result['status'],'ok')
            self.assertEqual(result['findings'][0]['text'],'A desk.')
            self.assertNotEqual(result['opening_review']['status'],'ok')

    def test_no_opening_in_an_excerpt(self):
        calls,result=self.local(answer(),True)
        self.assertEqual(len(calls),1)
        self.assertNotIn('opening_review',result)

    def test_technique_needs_support_in_the_cited_text(self):
        self.assertEqual(self.evaluate(technique='warning')[1]['reason'],'unsupported_technique')
        self.assertEqual(self.evaluate(technique='warning',support=['O1'])[1]['status'],'ok')
        self.assertNotIn('question',opening.schema(self.request)['properties']['technique']['enum'])
        self.assertNotIn('warning',opening.techniques([['S1',0,'Sorry about that.']],'en'))

    def test_conflicting_poses_are_not_interpreted_as_a_change(self):
        data=[row('V1',0,'A person standing near a screen.'),row('H1',1,'possible hand'),
              row('V2',2.5,'A person seated at a desk.')]
        sample=opening.request(data,'en',3)
        self.assertNotIn('V2',str(sample))
        self.assertEqual(len(data),3)

    def test_export_is_scoped_escaped_and_keeps_original_evidence(self):
        data=dict(partial=False,duration=8,language='en',source=None,product='Example',post=None,
                  speech=dict(status='ok',source='test',warnings=[],segments=[
                      dict(start=1,end=4,text='<start> later',
                           words=[dict(start=1,end=2,text='<start>'),dict(start=3,end=4,text='later')])]),
                  screen=dict(status='ok',source='test',lines=[],changes=[],samples=[]),
                  vision=dict(status='ok',scenes=[dict(start=0,end=0,text='A desk.')]),
                  opening_views=dict(status='ok',samples=12,hand_samples=1,
                                     scenes=[dict(start=1,end=1,text='possible hand')]))
        @contextmanager
        def model(*args,**kwargs):
            def generate(sample):
                if sample.get('hook_only'):
                    return answer(text='A change at a <desk>.')
                return dict(device=None,findings=[])
            yield 'fake',generate
        with patch('production.audience.model_paths',return_value=[Path(__file__)]), \
             patch('production.audience.local_model',model):
            report=breakdown.analyze(Path('.'),data,{},'llama')
        html=breakdown.render(report)
        self.assertIn('Личный опыт',html)
        self.assertNotIn('<desk>',html)
        self.assertIn('&lt;start&gt;',html.split('Контекст публикации')[0])
        self.assertNotIn('later',html.split('Контекст публикации')[0])
        self.assertIn('later',html.split('id="timeline"')[-1])
        self.assertIn('id="H1"',html)
        self.assertIn('Личный опыт',breakdown.markdown(report))
