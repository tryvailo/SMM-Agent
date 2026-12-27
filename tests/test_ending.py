import unittest

from trends import clip_review, ending


def row(key, start, text, **extra):
    return dict(id=key, start=start, end=start, text=text, **extra)


def clip():
    return dict(partial=False, duration=10, evidence=[
        row('V1', 0, 'A screen'),
        row('V2', 6, 'A person on a sofa near a laptop.'),
        row('S1', 8, 'I cannot remember the deadline.'),
        row('V3', 9, 'A person, a laptop and a phone.'),
        row('D1', 9, 'Buttons and a timer.')])


def review(data, kind, text, *refs):
    sample, _ = clip_review.timeline(data, 'en')
    accepted, rejected = clip_review.check([dict(kind=kind, text=text, refs=list(refs))], sample, data)
    return rejected[0]['reason'] if rejected else None


class Endings(unittest.TestCase):
    def test_same_pair_for_each_slot_without_inventing_references(self):
        sample, _ = clip_review.timeline(clip(), 'en')
        for kind in ('structure', 'hypothesis'):
            self.assertEqual(sample['required_refs_if_answering'][kind], ['V2', 'V3'])
        self.assertEqual([v[0] for v in sample['ending_pair']], ['V2', 'V3'])
        self.assertEqual(review(clip(), 'hypothesis', 'The laptop remains.', 'V3'), 'missing_context')
        self.assertIsNone(review(clip(), 'structure', 'The laptop remains.', 'V2', 'V3'))

    def test_pair_requires_distinct_views_and_full_clip(self):
        data = clip()
        data['partial'] = True
        self.assertNotIn('ending_pair', clip_review.timeline(data, 'en')[0])
        data['partial'] = False
        data['evidence'][1]['start'] = 9
        self.assertNotIn('ending_pair', clip_review.timeline(data, 'en')[0])
        del data['evidence'][:2]
        self.assertNotIn('ending_pair', clip_review.timeline(data, 'en')[0])

    def test_unreliable_screen_is_not_reintroduced_as_a_hint(self):
        r = row('V2', 9, 'Phone displaying a video call.')
        for reason in ('screen_mismatch', 'view_disagreement', 'ambiguous_ui'):
            hints = ending.frame_cues(r, [dict(code=reason, refs=['V2'])])
            self.assertIn('phone', hints)
            self.assertIn('UI unknown', hints)
            self.assertNotIn('video call', hints)

    def test_height_requires_one_direct_observation_without_preview(self):
        r = row('V2', 9, 'A laptop.')
        t = dict(role='phone_candidate', id='T1', path=[[9, [.1, .2, .2, .4]]])
        def height(tracks, checks=()):
            return ending.phone_height(dict(checks=checks, tracking=dict(tracks=tracks)), r)
        self.assertEqual(height([t]), .4)
        self.assertIsNone(height([dict(t, estimated=[9])]))
        self.assertIsNone(height([t, dict(t, id='T2')]))
        warning = dict(code='embedded_preview', refs=['V1'], track='T1')
        self.assertIsNone(height([t], [warning]))

    def test_speech_does_not_prove_what_is_read(self):
        self.assertEqual(review(clip(), 'hypothesis', 'She is reviewing a transcript.', 'V2', 'V3', 'S1'),
                         'inferred_activity')
        self.assertIsNone(review(clip(), 'hypothesis', 'The laptop remains visible.', 'V2', 'V3'))

    def test_posture_change_does_not_follow_from_captions(self):
        data = clip()
        data['evidence'][1]['text'] = 'Standing next to a vase.'
        data['evidence'][3]['text'] = 'Seated next to a vase.'
        self.assertEqual(review(data, 'structure', 'She goes from standing to seated.', 'V2', 'V3'),
                         'uncertain_posture')
        self.assertIsNone(review(data, 'structure', 'A vase is visible in both.', 'V2', 'V3'))

    def test_conflicting_graph_and_tablet_guesses(self):
        data = clip()
        data['evidence'][3].update(wide_text='A tablet and graph.', text='A phone with text.')
        for description in ('A tablet.', 'A graph.'):
            self.assertEqual(review(data, 'structure', description, 'V2', 'V3'), 'uncertain_detail')

    def test_incomplete_background_speech_is_not_an_obstacle(self):
        data = clip()
        data['evidence'][2]['text'] = "I'm not sure where we are with"
        self.assertEqual(review(data, 'conflict', 'The speaker is unsure.', 'S1'), 'fragment')
        self.assertIsNone(review(clip(), 'conflict', 'The deadline was forgotten.', 'S1'))

    def test_one_final_frame_and_speech_do_not_replace_a_pair(self):
        self.assertEqual(review(clip(), 'hypothesis', 'The person remains.', 'V3', 'S1'),
                         'missing_transition')
        self.assertEqual(review(clip(), 'structure', 'The screen changes.', 'V1', 'V2', 'V3'),
                         'missing_transition')
        self.assertIsNone(review(clip(), 'hypothesis', 'The laptop remains.', 'V2', 'V3', 'S1'))

    def test_paired_schema_still_allows_abstention_and_extra_sources(self):
        from trends.breakdown import review_schema
        sample, _ = clip_review.timeline(clip(), 'en')
        fields = review_schema(sample)['properties']
        for kind in ('structure', 'hypothesis'):
            refs = fields[kind]['properties']['refs']
            self.assertEqual(set(refs['items']['enum']), {'V2', 'V3', 'S1', 'D1'})
            self.assertEqual(refs.get('minItems', 0), 0)
        self.assertIn('V1', fields['hook']['properties']['refs']['items']['enum'])
        self.assertEqual(fields['claim']['properties']['refs']['maxItems'], 1)

    def test_missing_pose_evidence_does_not_establish_relocation(self):
        data = clip()
        data['evidence'][1]['text'] = 'A person at a desk with a laptop and phone.'
        data['evidence'][3]['text'] = 'A person on a sofa watching a laptop.'
        data['checks'] = [dict(code='separate_boxes', refs=['V2','V3'], times=[6, 9])]
        sample, shortened = clip_review.timeline(data, 'en')
        self.assertNotIn('at a desk', str(sample))
        self.assertNotIn('watching', str(sample))
        self.assertIn('watching', data['evidence'][3]['text'])
        self.assertEqual(shortened, ['V2','V3'])
        for reading in ('The person moves from a desk to the sofa.', 'A change in location.'):
            self.assertEqual(review(data, 'structure', reading, 'V2','V3'), 'inferred_location')

    def test_relative_size_never_uses_predicted_positions(self):
        data = clip()
        track = dict(role='phone_candidate',id='T1',path=[[6,[.1,.2,.1,.2]],[9,[.1,.2,.3,.5]]])
        data['tracking'] = dict(tracks=[track])
        frames = [v for v in data['evidence'] if v['id'].startswith('V')]
        self.assertIn('larger', str(ending.pair(data, frames)))
        track['estimated'] = [6]
        self.assertNotIn('larger', str(ending.pair(data, frames)))


class LocalPairRetry(unittest.TestCase):
    def assess(self, initial, retry=None, partial=False):
        from contextlib import contextmanager
        from pathlib import Path
        from unittest.mock import patch
        from trends import breakdown

        data = clip()
        data['partial'] = partial
        requests = []

        @contextmanager
        def model(folder, *, system, response_schema):
            def generate(sample):
                requests.append(sample)
                if len(requests) == 1:
                    self.assertEqual(system(sample), clip_review.RULES)
                    return dict(device=None, findings=[dict(kind='test', text='Try a shorter opening.',
                                                           refs=['V1']), *initial])
                self.assertEqual(len(requests), 2)
                self.assertEqual(system(sample), ending.RETRY_RULES)
                self.assertEqual(set(response_schema(sample)['required']), {'structure','hypothesis'})
                self.assertEqual([v[0] for v in sample['evidence']], ['V2','V3'])
                self.assertNotIn('deadline', str(sample))
                if isinstance(retry, Exception):
                    raise retry
                return retry
            yield 'local', generate

        with patch('production.audience.model_paths', return_value=[Path(__file__)]), \
                patch('production.audience.local_model', model):
            result = breakdown.assess(Path('.'), data, 'en', 'llama')
        self.assertEqual(result['findings'][0]['kind'], 'test')
        return result, len(requests)

    wrong = [dict(kind='structure', text='A jacket, then a grid of video calls.', refs=['V2', 'V3']),
             dict(kind='hypothesis', text='A close-up of a hand on the laptop.', refs=['V2', 'V3'])]
    empty = dict(text='', refs=[])

    def test_retry_only_uses_the_pair_and_keeps_the_first_exclusions(self):
        retry = dict(structure=dict(text='The laptop remains visible.', refs=['V2','V3']), hypothesis=self.empty)
        result, calls = self.assess(self.wrong, retry)
        self.assertEqual(calls, 2)
        self.assertEqual([r['reason'] for r in result['excluded']], ['unsupported_object']*2)
        self.assertEqual(result['ending_retry']['accepted'], ['structure'])
        self.assertEqual(result['findings'][1]['refs'], ['V2','V3'])

    def test_no_retry_after_abstention_or_success_or_on_excerpt(self):
        self.assertEqual(self.assess([])[1], 1)
        self.assertEqual(self.assess(self.wrong, partial=True)[1], 1)
        valid = dict(kind='structure', text='The laptop remains visible.', refs=['V2','V3'])
        self.assertEqual(self.assess([valid, self.wrong[-1]])[1], 1)

    def test_retry_failure_does_not_erase_primary_review(self):
        for response, status in [(TimeoutError(), 'unavailable'), ({}, 'invalid_response'),
                (dict(structure=dict(text='A screen.',refs=['V1', 'V3']), hypothesis=self.empty), 'invalid_response'),
                (dict(structure=self.empty, hypothesis=self.empty), 'insufficient_evidence')]:
            result, calls = self.assess(self.wrong, response)
            self.assertEqual(calls, 2)
            self.assertEqual(result['status'], 'ok')
            self.assertEqual(result['ending_retry']['status'], status)
            self.assertEqual(len(result['findings']), 1)

    def test_retry_cannot_bypass_pair_checks(self):
        retry = dict(structure=self.empty, hypothesis=dict(text='The laptop.', refs=['V3']))
        result, calls = self.assess(self.wrong, retry)
        self.assertEqual(calls, 2)
        self.assertEqual(result['ending_retry']['accepted'], [])
        self.assertEqual(result['excluded'][-1]['reason'], 'missing_context')


class UnsupportedNarrative(unittest.TestCase):
    def test_two_frames_do_not_prove_product_features(self):
        reason = review(clip(), 'hypothesis', "The tool's ability to retrieve notes.", 'V2', 'V3')
        self.assertEqual(reason, 'unverified_feature')

    def test_distant_speech_fragments_cannot_establish_one_conflict(self):
        data = clip()
        data['evidence'].insert(0, row('S2', 0, 'Sorry about that.'))
        self.assertEqual(review(data,'conflict','They disagree.', 'S2','S1'), 'disjoint_speech')

    def test_a_change_of_framing_needs_evidence(self):
        self.assertEqual(review(clip(),'structure','We see a wider view.', 'V2','V3'), 'unknown_framing')

    def test_visual_references_are_not_a_transcript(self):
        claim = 'The conversation concerns the deadline.'
        self.assertEqual(review(clip(),'hypothesis',claim,'V2','V3'), 'uncited_dialogue')
        self.assertIsNone(review(clip(),'hypothesis',claim,'V2','V3','S1'))

    def test_call_does_not_establish_screen_sharing(self):
        for claim in ('Successful sharing of the screen.', 'The user shared their screen.'):
            self.assertEqual(review(clip(),'hypothesis',claim,'V2','V3'), 'unconfirmed_sharing')

    def test_preview_from_an_earlier_scene_is_not_a_final_transition(self):
        data = clip()
        data['evidence'][0]['text'] = 'Video preview'
        self.assertEqual(review(data,'structure','A video preview, then a laptop.', 'V2','V3'),
                         'unsupported_object')


class SpatialRetry(unittest.TestCase):
    def test_separate_areas_do_not_prove_a_room_change_or_use(self):
        data = clip()
        data['checks'] = [dict(code='separate_boxes',refs=['V2','V3'],times=[6,9])]
        sample,_ = clip_review.timeline(data,'en')
        retry = ending.retry_sample(sample)
        self.assertNotIn('sofa', str(retry))
        self.assertIn('sofa', str(sample))
        self.assertIn('separate areas', str(retry))
        self.assertEqual(review(data, 'hypothesis', 'Continuity of device usage.', 'V2','V3'),
                         'inferred_use')

    def test_an_omission_is_not_a_negative_observation(self):
        for text in ('A sofa is absent from the last view.', 'The laptop appears only in the second view.'):
            self.assertEqual(review(clip(),'structure',text,'V2','V3'), 'unconfirmed_absence')

    def test_cited_ids_are_not_screen_numbers(self):
        self.assertIsNone(review(clip(),'structure','A laptop in V2 and V3.', 'V2','V3'))
        for s in ('A laptop in V1 and V3.', 'A laptop in V2, with 2%.', 'A laptop in V3.5.'):
            self.assertEqual(review(clip(),'structure',s,'V2','V3'), 'unsupported_number')


class ClosingQuote(unittest.TestCase):
    def test_final_spoken_request_takes_precedence_but_does_not_rewrite_ai(self):
        from trends.story_mechanics import build
        data = clip()
        data.update(cta=['S1'],checks=[],ai=dict(findings=[
            dict(kind='hypothesis',text='Furniture remains visible.',refs=['V2','V3'])]))
        line = data['evidence'][2]
        line['text'] = 'Get yours today.'
        result = build(data,{})['parts']['payoff']
        self.assertEqual(result,dict(source='quote',text=line['text'],refs=['S1']))
        line['end'] = 2
        line['start'] = 1
        self.assertEqual(build(data,{})['parts']['payoff']['source'],'hypothesis')
        data['partial'] = True
        self.assertNotIn('payoff',build(data,{})['parts'])
