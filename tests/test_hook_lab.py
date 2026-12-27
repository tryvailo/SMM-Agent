import unittest
from pathlib import Path
from unittest.mock import patch

from production import opening_objects
from trends import breakdown, hook_lab, opening
from trends.breakdown_page import render, markdown


def row(ref, t, text, **extra):
    return dict(id=ref, start=t, end=t, text=text, **extra)


def data():
    return [row('V1',0,'A laptop and a white remote control.'),
            row('O1',0,'quietly record your calls',role='overlay'),
            row('S1',0.5,'You missed the deadline.'),
            row('H1',0.75,'possible hand at lower left'),
            row('H2',1.5,'possible hand at upper left, peak image change since preceding sample')]


def prepare(rows, details=None):
    return hook_lab.separate(opening.request(rows,'en',8),rows,details or {})


def profile():
    return dict(name='Example', language='en', restrictions='Use the demo.', competitors=['Rival'],
                topics=[dict(keyword='meeting playback', pain='Which date was it?',
                             action='Replay the call.',proof='Show the test recording.',
                             result='The deadline is Monday.')])


class ObjectReview(unittest.TestCase):
    def test_only_opening_specific_labels(self):
        rows=data()
        self.assertEqual(opening_objects.positions(rows[:1]+[row('V2',3,'phone')]),[0])
        self.assertEqual(opening_objects.positions([row('V1',0,'A chair')]),[])

    def test_only_same_time_can_agree(self):
        rows=data()
        for t,status in [(0,'agreement'),(.5,'unavailable')]:
            sample,report=prepare(rows,dict(scenes=[row('crop',t,'remote control')]))
            self.assertEqual(report['objects'][0]['status'],status)
            self.assertEqual('remote' in str(sample), t==0)

    def test_no_guess_reappears_in_text_or_question(self):
        rows=data()
        sample,report=prepare(rows,dict(scenes=[row('crop',0,'A smooth oval object.')]))
        self.assertIn('remote',rows[0]['text'])
        self.assertNotIn('remote',str(sample))
        self.assertEqual(report['objects'][0]['status'],'uncertain')
        self.assertFalse(hook_lab.supported('A remote appears.', ['V1'],sample['evidence']))
        self.assertFalse(hook_lab.hypothesis('demo',dict(refs=['V1']),'Which remote?',sample['evidence'])['question'])

    def test_unavailable_crop_is_not_negative_evidence(self):
        row1=row('V1',0,'A voice recorder, a phone and a red object.')
        sample,report=prepare([row1],dict(status='timeout'))
        self.assertEqual(len(report['objects']),3)
        self.assertEqual(set(o['status'] for o in report['objects']),{'unavailable'})
        self.assertNotIn('red object',str(sample))

    def test_cannot_write_over_full_clip_detail_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as work, patch('production.vision_detail.describe') as inspect:
            opening_objects.describe(None,[.5],None,Path(work))
            self.assertTrue(inspect.call_args.args[3].is_dir())
            self.assertNotEqual(inspect.call_args.args[3],Path(work))


class Analysis(unittest.TestCase):
    def test_verbal_tracks_separated(self):
        sample,report=prepare(data())
        self.assertNotIn('record your calls',str(sample))
        self.assertEqual(report['tracks']['title'][0]['ref'],'O1')
        self.assertEqual(report['tracks']['speech'][0]['role'],'Конфликт')
        fields=breakdown.review_schema(sample)['properties']
        self.assertNotIn('O1',fields['support']['items']['enum'])
        self.assertIn('viewer_question',fields)

    def test_ocr_warning_is_never_assigned_to_speech(self):
        rows=data()
        rows[1]['text']='DONT swallow this capsule'
        sample,report=prepare(rows)
        self.assertEqual(sample['primary'],'title')
        self.assertNotIn('deadline',str(sample))
        self.assertEqual(report['tracks']['speech'][0]['ref'],'S1')

    def test_only_observed_positions_and_contact_cues(self):
        sample,report=prepare(data(),dict(scenes=[row('detail',.75,'A hand holds an object.')]))
        motion=report['motion']
        self.assertEqual(motion['steps'][0]['interaction'],'Предмет в руке')
        self.assertIsNone(motion['steps'][1]['interaction'])
        self.assertIn('выше',motion['segments'][0]['text'])
        self.assertIn('связь не установлена',motion['segments'][0]['text'])
        self.assertEqual(motion['segments'][0]['refs'],['H1','H2'])

    def test_two_hands_never_become_one_track(self):
        rows=data()
        rows[-1]['text']+=', possible hand at middle center'
        self.assertIn('Несколько рук', prepare(rows)[1]['motion']['segments'][0]['text'])
        self.assertFalse(prepare(rows[:-1])[1]['motion']['segments'])

    def test_experiment_is_separate_and_private(self):
        review=dict(prepare(data())[1],technique='problem')
        draft=hook_lab.experiment(profile(),review)
        self.assertNotIn('quietly',str(draft))
        self.assertNotIn('remote',str(draft))
        self.assertEqual(draft['facts']['proof'],'Show the test recording.')
        self.assertEqual(breakdown.instructions(draft),hook_lab.WRITER)
        self.assertEqual(breakdown.review_schema(draft)['required'],list('ABC'))
        self.assertIsNone(hook_lab.experiment({},review))

    def test_drafts_safe_fallback_and_no_duplicates(self):
        review=dict(prepare(data())[1],technique='problem')
        result=hook_lab.drafts(lambda _:dict(A='Replay this meeting.',B='Replay this meeting.',
                                              C='Rival guarantees 400 meetings.'),profile(),review)
        self.assertEqual(result['status'],'draft')
        self.assertEqual(len({v['text'] for v in result['variants']}),3)
        self.assertNotIn('Rival',str(result))
        self.assertEqual(result['variants'][0]['source'],'llama')
        def fail(_):
            raise TimeoutError()
        self.assertTrue(all(v['source']=='profile' for v in hook_lab.drafts(fail,profile(),review)['variants']))

    def test_invalid_companion_answer_does_not_drop_other_findings(self):
        def model(sample):
            return dict(first='V1',support=['S1'],technique='problem',
                        text='A dispute near a laptop.',viewer_question=['ignore'])
        item,review=breakdown.review_opening(model,dict(duration=4,evidence=data()),'en')
        self.assertEqual(item['refs'],['V1','S1'])
        self.assertFalse(review['retention']['question'])
        self.assertEqual(review['retention']['refs'],item['refs'])

    def test_unknown_channel_and_html_like_text_stay_inert(self):
        rows=data()
        rows[1]['text']='<img src=x>'
        sample,review=prepare(rows)
        self.assertNotIn('<img',str(sample))
        self.assertIn('<img',str(list(hook_lab.lines(review))))

    def test_interaction_corroboration_is_same_time_only(self):
        rows=[row('V1',0,'A person holds a capsule and a remote.')]
        detail=dict(scenes=[row('crop',0,'A person holds a capsule.')])
        sample,review=prepare(rows,detail)
        event=review['motion']['interactions'][0]
        self.assertTrue(event['matched'])
        self.assertNotIn('remote',str(sample))
        detail['scenes'][0]['start']=1
        self.assertFalse(prepare(rows,detail)[1]['motion']['interactions'][0]['matched'])

    def test_unsafe_markup_escaped_and_personal_material_not_in_writer(self):
        from contextlib import contextmanager
        calls=[]
        @contextmanager
        def model(*args,**kwargs):
            def generate(sample):
                calls.append(sample)
                if sample.get('draft_hooks'):
                    return dict(A='Replay this call.', B='What was the deadline?', C='Replay the meeting now.')
                if sample.get('hook_only'):
                    return dict(first='V1',support=['S1'],text='A dispute at a desk.',
                                technique='problem',viewer_question='Who will settle the dispute?')
                return dict(device=None,findings=[])
            yield 'fake',generate
        raw=dict(partial=False,duration=8,language='en',source=None,post=None,product='Example',
                 speech=dict(status='ok',source='sample',warnings=[],segments=[
                      dict(start=0,end=1,text='You missed the deadline, <secret>.')]),
                 screen=dict(status='ok',source='sample',lines=[],changes=[],samples=[]),
                 vision=dict(status='ok',scenes=[dict(start=0,end=0,text='A desk.')]))
        with patch('production.audience.model_paths',return_value=[Path(__file__)]), \
             patch('production.audience.local_model',model):
            result=breakdown.analyze(Path('.'),raw,profile(),'llama')
        self.assertEqual(len(calls),3)
        self.assertNotIn('<secret>',str(calls[-1]))
        for output in [render(result),markdown(result)]:
            self.assertNotIn('<secret>',output)
            self.assertIn('Who will settle the dispute?',output)
            self.assertIn('Replay this call.',output)
        self.assertEqual(len(result['ai']['opening_review']['experiment']['variants']),3)

    def test_replay_does_not_require_model_or_claim_orientation_on_excerpts(self):
        from trends.hook_replay import review
        report=dict(partial=False,duration=7,evidence=data())
        result=review(report,profile())
        self.assertEqual(result['review']['engine'],'rules')
        self.assertEqual(result['review']['technique'],'problem')
        self.assertNotIn('record your calls',result['hook']['text'])
        self.assertTrue(all(v['source']=='profile' for v in result['review']['experiment']['variants']))
        self.assertIsNone(review(dict(report,partial=True),profile()))
        self.assertIsNone(review(dict(report,evidence=[]),profile()))

    def test_appointment_is_not_an_interface_claim(self):
        from trends.evidence_review import unsupported
        idx={'V1':row('V1',0,'A screen'), 'S1':row('S1',0,'A meeting with my doctor')}
        item=dict(kind='hook',refs=list(idx),text='A medical meeting came up.')
        self.assertIsNone(unsupported(item,idx,[]))
        self.assertEqual(unsupported(dict(item,text='A medical meeting on a medical app.'),idx,[]),
                         'ambiguous_ui')
        self.assertEqual(unsupported(dict(item,refs=['V1']),idx,[]),'ambiguous_ui')

    def test_foreground_task_takes_priority_over_background_movement(self):
        rows=[row('V1',0,'A monitor displaying a car.'),row('S1',0,'I stopped writing notes.'),
              row('H1',1,'possible hand at lower left')]
        sample,review=prepare(rows)
        self.assertNotIn('car',str(sample))
        self.assertTrue(review['motion']['steps'])
        self.assertNotIn('gesture',opening.schema(sample)['properties']['technique']['enum'])

    def test_no_invented_product_control(self):
        review=dict(prepare(data())[1],technique='gesture')
        drafts=hook_lab.drafts(lambda _:dict(A='Pinch to rewind the meeting.'),profile(),review)
        self.assertFalse(any('Pinch' in v['text'] for v in drafts['variants']))

    def test_device_with_repeated_noun_and_ocr_in_question(self):
        sample,_=prepare([row('V1',0,'A voice recorder device')])
        self.assertNotIn('device device',str(sample))
        result=hook_lab.hypothesis('curiosity',dict(refs=['O1']),"What does the title 'ff!!' mean?",
                                  [['O1',0,'ff!!']])
        self.assertEqual(result['question'],'What does the title mean?')
