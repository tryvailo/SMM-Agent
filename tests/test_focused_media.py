import unittest
from unittest.mock import patch

import numpy as np

from production import focused_vision as focus, optical_flow as flow, tracking
from trends import breakdown, clip_review, evidence_review, story_mechanics


def row(key,time,text,**extra):
    return dict(id=key,start=time,end=time,text=text,**extra)


def track():
    return dict(kind='portrait',start=0,end=.75,path=[
        [t,[.25+.025*i,.25,.4,.5]] for i,t in [(0,0),(1,.25),(3,.75)]])


class FlowTests(unittest.TestCase):
    def test_missing_backend_preserves_detections(self):
        det=dict(kind='person',box=[.1,.1,.5,.5],confidence=.9)
        with patch.object(flow,'backend',return_value=None):
            motion=focus.follow([],dict(status='ok',frames=[[det]]*3),[],[])
        self.assertEqual(motion['flow']['status'],'unavailable')
        self.assertEqual(len(motion['tracks'][0]['path']),3)

    def test_forward_backward_return_and_boundary(self):
        cv=flow.backend()
        if cv is None:
            self.skipTest('optional OpenCV unavailable')
        source=np.random.default_rng(0).integers(0,255,(120,160,3),dtype=np.uint8)
        images=[np.roll(source,4*i,axis=1) for i in range(8)]
        t=track()
        flow.extend(cv,images,[t],[1.25],tracking.overlap)
        self.assertEqual(t['estimated'],[.5,1.])
        self.assertAlmostEqual(dict(t['path'])[.5][0],.30,delta=.01)
        self.assertEqual(t['end'],1.)
        self.assertEqual(len(t['path']),len(dict(t['path'])))
        blank=np.zeros((120,160),dtype='uint8')
        self.assertIsNone(flow.advance(cv,blank,blank,[.1,.1,.4,.5]))

    def test_disagreement_is_not_interpolated(self):
        cv=flow.backend()
        if cv is None:
            self.skipTest('optional OpenCV unavailable')
        t=track()
        def predict(cv,a,b,box):
            return [.1 if a[0,0]<b[0,0] else .7,.2,.2,.3]
        with patch.object(flow,'advance',side_effect=predict):
            flow.extend(cv,np.stack([np.full((10,10,3),i,dtype=np.uint8) for i in range(4)]),[t],[],tracking.overlap)
        self.assertEqual(t['estimated'],[])

    def test_motion_selection_does_not_displace_endpoints(self):
        sample=np.zeros((15,480,270,3),dtype=np.uint8)
        sample[4:8]=255
        selected=focus.adaptive(sample,[dict(start=0),dict(start=3.5)],[1])
        self.assertIn((6,'after_change'),selected)
        self.assertIn((4,'motion_peak'),selected)
        self.assertEqual(focus.adaptive(sample[:3],[dict(start=0),dict(start=.5)],[]),[])

    def test_no_synthetic_crop_or_repeated_screen(self):
        t=track()
        t.update(role='phone_candidate',id='T2',estimated=[.75])
        views=focus.screens([t],[])
        self.assertEqual(len(views),1)
        self.assertNotEqual(views[0]['time'],.75)
        self.assertEqual(focus.screens([],[row('V1',0,'A tree.')]),[])
        self.assertEqual(focus.screens([],[row('V1',0,'Laptop screen')])[0]['kind'],'scene')


class SourceChecks(unittest.TestCase):
    def test_different_claims_in_speech_and_overlay(self):
        rows=[row('O1',0,'Save 50%',role='overlay'),row('S1',0,'Save 20%')]
        checks=evidence_review.inspect(dict(evidence=rows))
        self.assertEqual(checks,[dict(code='quantity_mismatch',refs=['S1','O1'])])
        self.assertEqual(evidence_review.unsupported(dict(kind='hypothesis',text='Save 20%',refs=['S1']),
                        {'S1':rows[1]},checks),'quantity_mismatch')
        rows[0]['start']=4
        self.assertEqual(evidence_review.inspect(dict(evidence=rows)),[])

    def test_visual_guess_does_not_establish_an_app(self):
        r=row('V1',0,'Phone with a health app',wide_text='A smartphone showing an audio waveform')
        d=row('D1',0,'An audio waveform.',track='T1')
        data=dict(evidence=[r,d],tracking=dict(tracks=[dict(id='T1',role='phone_candidate',anchors=['V1'])]))
        checks=evidence_review.inspect(data)
        self.assertEqual({x['code'] for x in checks},{'ambiguous_ui','view_disagreement','screen_mismatch'})
        for phrase,code in [('Phone with health app','ambiguous_ui'),('A map on a phone','ambiguous_ui'),
                            ('Phone is recording','unverified_recording')]:
            self.assertEqual(evidence_review.unsupported(dict(kind='structure',text=phrase,refs=['V1']),{'V1':r},checks),code)

    def test_screen_elements_are_not_app_names_or_guessed_times(self):
        desc='A waveform and timer 01:29 with navigation buttons.'
        self.assertEqual(evidence_review.screen_cues(desc),['waveform','timer','buttons'])
        self.assertNotIn('map',evidence_review.tags(desc))
        self.assertEqual(evidence_review.screen_cues('No timer is legible.'),[])
        data=dict(evidence=[row('D1',2,desc)],duration=3,partial=False,checks=[],ai=dict(findings=[]))
        story=story_mechanics.build(data,{})
        self.assertEqual(story['parts']['demo']['text'],'waveform, timer, buttons')
        self.assertNotIn('01:29',str(clip_review.timeline(data,'en')[0]))

    def test_screen_view_is_not_a_new_ending(self):
        data=dict(partial=False,duration=10,evidence=[row('V1',0,'A desk'),row('V2',7,'A phone'),
                    row('V3',9,'A desk'),row('D1',9,'Buttons')])
        sample,_=clip_review.timeline(data,'en')
        self.assertEqual(sample['last_frames'],['V2','V3'])
        self.assertIn('D1',[c[0] for c in sample['evidence']])
        self.assertEqual(clip_review.check([dict(kind='conflict',text='Tension',refs=['V1'])],sample,data)[1][0]['reason'],
                         'conflict_source')

    def test_topic_draft_separate_from_untrusted_evidence(self):
        profile=dict(topics=[dict(keyword='recipes',pain='Hungry',proof='Prepare food',action='cook',result='dish'),
                             dict(keyword='dictation',pain='Typing',proof='Test',action='Speak.',result='Text.')])
        rows=[row('S1',0,'I stopped typing with dictation.'),row('V1',0,'Laptop'),row('V2',3,'Settings on a phone.')]
        data=dict(duration=4,evidence=rows,partial=False,checks=[],ai=dict(findings=[]))
        story=story_mechanics.build(data,profile)
        self.assertEqual(story['adaptation']['action'],'Speak.')
        self.assertEqual(story['parts']['conflict']['refs'],['S1'])
        self.assertEqual(story['parts']['payoff']['source'],'last_view')
        excerpt=story_mechanics.build(dict(data,partial=True),profile)
        self.assertIsNone(excerpt['adaptation'])
        self.assertNotIn('payoff',excerpt['parts'])

    def test_html_and_markdown_escape_extra_views(self):
        from pathlib import Path
        data=dict(post=None,partial=False,duration=5,product='Demo',language='en',source=None,
            speech=dict(status='ok',source='test',warnings=[],segments=[]),
            vision=dict(status='ok',scenes=[row('V1',1,'A laptop')]),
            screen=dict(lines=[],changes=[],status='ok',samples=[],source='apple'),
            focus=dict(status='ok',screens=[row('D1',1,'<script>red</script>',track=None)]))
        d=breakdown.analyze(Path('.'),data,{},'off')
        for doc in (breakdown.render(d),breakdown.markdown(d)):
            self.assertNotIn('<script>',doc)
            self.assertIn('&lt;script&gt;',doc)

    def test_preview_inside_an_app_is_not_a_physical_phone(self):
        from trends.media_signals import motion_context
        from trends.breakdown_page import motion
        panel=track()
        panel.update(role='phone_candidate',id='T1',anchors=['V1'],span=.75,control_hits=3)
        data=dict(evidence=[row('V1',0,'An app preview of a phone.'),
                           row('D1',.25,'A waveform icon.',track='T1',kind='phone_candidate')],
                  partial=False,duration=1,tracking=dict(status='ok',samples=4,tracks=[panel]))
        data['checks']=evidence_review.inspect(data)
        self.assertEqual([c['code'] for c in data['checks']],['embedded_preview'])
        self.assertEqual(motion_context(data),[])
        self.assertEqual(clip_review.timeline(data,'en')[0]['evidence'][-1][2]['view'],'preview')
        self.assertIn('превью',list(motion(data))[-1][0])

    def test_spatial_fallback_preserves_the_distinction_between_boxes_and_gaze(self):
        frames=[row('V1',0,'A video call.'),row('V2',2,'A smartphone.'),row('V3',3,'A person is watching a call.')]
        t=dict(id='T1',role='phone_candidate',anchors=['V2'],start=1,path=[[1,[]],[2,[]],[3,[]]],estimated=[1])
        warning=dict(code='separate_boxes',track='T1',person='T2',times=[2,2.5,3],refs=['V2','V3'])
        data=dict(partial=False,duration=4,evidence=frames,checks=[warning],tracking=dict(tracks=[t]),
                  ai=dict(findings=[]))
        parts=story_mechanics.build(data,{})['parts']
        self.assertEqual(parts['payoff']['source'],'track')
        self.assertEqual(parts['action']['refs'],['V1','V2'])
        self.assertIn('2 с',parts['action']['text'])
        self.assertNotIn('watching',str(parts))
        warning['times']=[2]
        self.assertNotIn('payoff',story_mechanics.build(data,{})['parts'])

    def test_final_screen_is_a_cue_not_an_assertion_of_recording(self):
        frames=[row('V1',0,'Video call'),row('V2',3,'A phone.'),row('D1',3,'Waveform and timer.',track='T1')]
        t=dict(id='T1',role='phone_candidate',anchors=['V2'],start=3,path=[[3,[]]])
        data=dict(partial=False,duration=4,evidence=frames,checks=[dict(code='view_disagreement',refs=['V2'])],
                  tracking=dict(tracks=[t]),ai=dict(findings=[]))
        part=story_mechanics.build(data,{})['parts']['payoff']
        self.assertEqual(part['source'],'elements')
        self.assertEqual(part['refs'],['V2','D1'])

    def test_outcome_promise_stays_a_quote(self):
        r=row('S1',0,'Never miss important information.')
        item=dict(kind='hypothesis',text=r['text'],refs=['S1'])
        self.assertEqual(evidence_review.unsupported(item,{'S1':r},[]),'unsupported_promise')
        self.assertIsNone(evidence_review.unsupported(dict(item,kind='claim'),{'S1':r},[]))
        self.assertIsNone(evidence_review.unsupported(dict(item,text='A student reviews the transcript.'),{'S1':r},[]))
