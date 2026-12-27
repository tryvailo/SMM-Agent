import unittest
from unittest.mock import patch
from pathlib import Path

from trends import breakdown
from trends.clip_review import timeline, cost


def example():
    return dict(product='Demo',market='US',post=None,source=None,duration=12,partial=False,language='en',
                speech=dict(segments=[dict(start=0,end=1,text='Do not share.'),
                                      dict(start=10,end=11,text='The end.')],warnings=[],status='ok',source='apple'),
                screen=dict(lines=[],changes=[],status='ok',samples=[],source='apple'),
                vision=dict(status='ok',scenes=[dict(start=0,end=0,text='A laptop on a desk.'),
                        dict(start=6,end=6,text='A phone shows a waveform.'),
                        dict(start=11,end=11,text='A <chair>.',wide_text='A person on a sofa.',view='center')]))


def item(kind,text,*refs):
    return dict(kind=kind,text=text,refs=list(refs))


class ClipTests(unittest.TestCase):
    def review(self,data,items,device=None):
        with patch('production.transcribe.native',return_value=dict(device=device,findings=items)) as call:
            report=breakdown.analyze(Path('.'),data,{},'apple')
            self.assertEqual(call.call_count,1)
            return report

    def test_views_share_one_id_dense_ocr_cannot_hide_the_end(self):
        data=example()
        data['screen']['lines']=[dict(text=f'Line {i} '+('雪'*100),start=1,end=1,zone='top',confidence=1) for i in range(300)]
        r=self.review(data,[item('structure','A phone, then a sofa.','V2','V3')])
        sample,_=timeline(r,'en')
        self.assertLessEqual(cost(sample['evidence']),4000)
        self.assertEqual(sample['last_frames'],['V2','V3'])
        self.assertEqual(sample['evidence'][-1],['V3',11,dict(wide='A person on a sofa.',detail='A <chair>.')])
        self.assertTrue({'S1','S2','V1','V2','V3'}<=set(r['ai']['included']))
        self.assertGreater(r['ai']['omitted_count'],0)
        self.assertEqual(len(r['screen']['lines']),300)
        for text in (breakdown.render(r),breakdown.markdown(r)):
            self.assertIn('A person on a sofa.',text)
            self.assertIn('&lt;chair&gt;',text)
            self.assertNotIn('<chair>',text)

    def test_unsubstantiated_statements_are_excluded_individually(self):
        r=self.review(example(),[
            item('claim','Do not share.','S1'),item('structure','A GPS tracker appears.','V2','V3'),
            item('hypothesis','The final frame shows a phone.','V1','V2'),
            item('hook','A 45% increase.','V1'),item('test','Compare openings.','V1'),
            item('test','Another test.','V2')])
        self.assertEqual([f['level'] for f in r['ai']['findings']],['quoted','experiment'])
        self.assertEqual([f['reason'] for f in r['ai']['excluded']],
                         ['unsupported_detail','unsupported_ending','unsupported_number','duplicate'])
        self.assertNotIn('GPS tracker',breakdown.render(r))

    def test_no_converting_a_crop_or_a_paraphrase_into_a_quote(self):
        r=self.review(example(),[item('claim','Do share.','S1'),item('claim','A <chair>.','V3')])
        self.assertEqual(r['ai']['status'],'insufficient_evidence')
        self.assertEqual(r['ai']['findings'],[])
        self.assertEqual([x['reason'] for x in r['ai']['excluded']],['changed_quote','claim_source'])

    def test_visual_failure_and_excerpt_do_not_create_visual_endings(self):
        data=example()
        data['vision']=dict(status='timeout',scenes=[])
        r=self.review(data,[item('hypothesis','The final frame shows a phone.','S2')])
        self.assertFalse(r['ai']['findings'])
        self.assertIn('Без визуального анализа',breakdown.render(r))
        data=example()
        data['partial']=True
        r=self.review(data,[item('hook','A laptop.','V1'),
                            item('hypothesis','The final shot ends the clip.','V1','V3')])
        self.assertFalse(r['ai']['findings'])
        self.assertIsNone(r['device'])

    def test_only_prompt_sources_can_be_used(self):
        data=example()
        data['screen']['changes']=[2]
        r=self.review(data,[item('claim','Do not share.','M1')])
        self.assertEqual(r['ai']['status'],'invalid_response')
        self.assertNotIn('M1',r['ai']['included'])

    def test_hook_and_transition_have_temporal_requirements(self):
        r=self.review(example(),[item('hook','This is the start.','V2'),
                                  item('structure','A laptop.','V1','V3'),
                                  item('hypothesis','A couch suggests a pause.','V3')],device='demo')
        self.assertEqual([e['reason'] for e in r['ai']['excluded']],
                         ['not_opening','missing_transition','missing_context'])
        self.assertIsNone(r['ai']['device'])

    def test_device_requires_a_visual_source_even_if_named_in_ocr(self):
        data=example()
        data['screen']['lines']=[dict(text='phone',start=0,end=1,zone='top',confidence=1)]
        r=self.review(data,[item('hook','A smartphone shows a title.','V1','O1'),
                            item('structure','The phone is followed by a sofa.','V2','V3')])
        self.assertEqual(r['ai']['excluded'][0]['reason'],'unsupported_object')
        self.assertEqual(r['ai']['findings'][0]['level'],'hypothesis')

    def test_inline_quote_must_come_from_cited_source(self):
        r=self.review(example(),[item('hook','A laptop with “The end.”','V1','S1')])
        self.assertEqual(r['ai']['excluded'][0]['reason'],'changed_quote')

    def test_similar_titles_keep_different_numbers(self):
        from trends.clip_review import overlay_candidates
        lines=[dict(text=s) for s in ['Day 10 of the challenge!', 'Day 10 of the challenge', 'Day 11 of the challenge']]
        self.assertEqual(overlay_candidates(lines),[lines[0],lines[2]])

    def test_no_visual_invention_from_text_only(self):
        data=example()
        data['vision']=dict(status='disabled',scenes=[])
        r=self.review(data,[item('hook','A visible person at a desk.','S1'),
                            item('claim','Do not share.','S1')])
        self.assertEqual(r['ai']['excluded'][0]['reason'],'missing_visual')
        self.assertEqual(r['ai']['findings'][0]['level'],'quoted')

    def test_final_id_does_not_override_wrong_description(self):
        r=self.review(example(),[item('structure','Finally the phone shows a waveform.','V2','V3')])
        self.assertEqual(r['ai']['excluded'][0]['reason'],'unsupported_ending')
        r=self.review(example(),[item('structure','A phone shows a waveform, then finally a person on the sofa.','V2','V3')])
        self.assertEqual(r['ai']['findings'][0]['kind'],'structure')
