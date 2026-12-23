import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from production.reel_plan import assess, schedule, validate, check_times
from production.reel_cut import preview, record
from reel_bundle import FILES, bundle, fingerprint

ROOT = Path(__file__).resolve().parents[1]


class ReelChecks(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT/'examples/reels/quiz.json').read_text())
        self.profile = json.loads((ROOT/'templates/archive-reel.json').read_text())

    def check(self):
        validate(self.data, self.profile, ROOT)

    def test_pitch(self):
        self.check()
        self.assertEqual(assess(self.data, self.profile), dict(score=8.75, decision='Draft'))
        self.profile['threshold'] = 9
        self.assertEqual(assess(self.data, self.profile)['decision'], 'Rework')
        self.data['sources']['1']['verified'] = False
        self.assertEqual(assess(self.data, self.profile)['decision'], 'Verify')
        self.assertRaises(ValueError, self.check)

    def test_missing_source(self):
        del self.data['sources']['1']
        self.assertRaises(ValueError, self.check)

    def test_wrong_key(self):
        self.data['scenes'][0]['answer'] = 'A'
        self.assertRaises(ValueError, self.check)

    def test_duplicate(self):
        self.data['scenes'][0]['choices'][2] = '  moon'
        self.assertRaises(ValueError, self.check)

    def test_rights_and_media(self):
        self.data['sources']['1']['rights'] = 'unknown'
        self.assertRaises(ValueError, self.check)
        self.data['sources']['1']['rights'] = 'review'
        self.data['scenes'][0]['image'] = '../anything.png'
        self.assertRaises(ValueError, self.check)

    def test_story_proof(self):
        self.data = json.loads((ROOT/'examples/reels/story.json').read_text())
        self.check()
        self.data['scenes'][-1]['proofImage'] = 'proof.jpg'
        with self.assertRaisesRegex(ValueError, 'documentary proof'):
            self.check()

    def test_timer(self):
        shots = schedule(self.data, self.profile, [300]*6)
        self.assertEqual(shots[0]['timer'], 312)
        self.assertEqual(shots[0]['end'] - shots[0]['timer'], 210)
        self.assertGreaterEqual(shots[2]['start'] - shots[1]['cues'][-1]['end'], 60)
        shots[0]['timer'] -= 1
        self.assertRaisesRegex(ValueError, 'overlaps', check_times, shots, self.profile)

    def test_duration(self):
        self.profile['limit'] = 10
        self.assertRaisesRegex(ValueError, 'limit', schedule, self.data, self.profile)

    def test_long_caption(self):
        self.data['scenes'][0]['speech'][0] = 'long ' * 30
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaisesRegex(ValueError, 'phone', preview, self.data, self.profile, ROOT,
                                   schedule(self.data, self.profile), Path(tmp))

    @patch('production.reel_cut.narration.available', return_value=False)
    @patch('production.reel_cut.narration.remote')
    def test_missing_key(self, remote, available):
        args = argparse.Namespace(voice_provider='openai', voice=None)
        self.assertRaisesRegex(ValueError, 'Missing OpenAI key', record, self.data,
                               self.profile, [], ROOT, args)
        remote.assert_not_called()

    @patch('production.reel_cut.narration.remote')
    def test_missing_setup(self, remote):
        args = argparse.Namespace(voice_provider='openai', voice=None)
        self.profile['voices']['openai'] = None
        self.assertRaises(ValueError, record, self.data, self.profile, [], ROOT, args)
        del self.profile['catalog']['formats']['challenge']
        self.assertRaises(KeyError, self.check)
        del self.profile['catalog']
        self.assertRaises(KeyError, self.check)
        remote.assert_not_called()

    def test_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            final = base/'final'
            final.mkdir()
            for name in (*FILES, 'answer.json'):
                (final/name).write_text('example')
            report = dict(project='Test', title='<test>', format='challenge',
                          technical='decoded', catalog=self.profile['catalog'], files=fingerprint(final))
            (base/'report.json').write_text(json.dumps(report))
            bundle([base], base/'one.zip')
            with ZipFile(base/'one.zip') as z:
                self.assertEqual(len(z.namelist()), 7)
                self.assertIn(b'&lt;test&gt;', z.read('START.html'))
            self.assertRaisesRegex(ValueError, 'Duplicate', bundle, [base, base], base/'two.zip')
            (final/'video.mp4').write_text('modified')
            self.assertRaisesRegex(ValueError, 'changed', bundle, [base], base/'three.zip')
