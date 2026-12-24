import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from production.engine import audio
from production.reel_audit import sound_check
from production.reel_cut import record
from production.reel_ending import end_voice
from production.reel_plan import schedule, validate
from production.reel_voice import digest, tasks_for

ROOT = Path(__file__).resolve().parents[1]


class Ending(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.wav = self.base/'close.wav'
        audio.wav(self.wav, np.full(audio.SR, .075))
        self.cfg = dict(file=self.wav.name, sha256=digest(self.wav),
                        credit='Test fixture', text='See you soon.')
        self.profile = json.loads((ROOT/'templates/archive-reel.json').read_text())
        self.profile.update(montage=dict(endVoice=self.cfg), outro=3)
        self.data = json.loads((ROOT/'examples/reels/quiz.json').read_text())
        validate(self.data, self.profile, self.base)

    def plan(self):
        return schedule(self.data, self.profile, ending=end_voice(self.profile, self.base))

    def test_profile_checks(self):
        for change in [dict(file='../close.wav'), dict(file='gone.wav'),
                       dict(sha256='wrong'), dict(credit=''), dict(text='')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                end_voice(dict(montage=dict(endVoice={**self.cfg, **change})), self.base)
        (self.base/'link.wav').symlink_to(self.wav)
        self.cfg['file'] = 'link.wav'
        self.assertRaises(ValueError, self.plan)
        self.cfg['file'] = self.wav.name
        audio.wav(self.wav, np.zeros(audio.SR))
        self.cfg['sha256'] = digest(self.wav)
        self.assertRaisesRegex(ValueError, 'Silent', self.plan)

    def test_timing_and_duplicate(self):
        self.profile['outro'] = 1
        self.assertRaisesRegex(ValueError, 'exceeds', self.plan)
        self.profile['outro'] = 3
        self.data['scenes'][-1]['explain'] += ['SEE you', 'soon!']
        self.assertRaisesRegex(ValueError, 'already', self.plan)

    @patch('production.reel_voice.narration.available', return_value=True)
    @patch('production.reel_voice.narration.remote')
    def test_no_extra_request_and_offline_replay(self, remote, available):
        args = argparse.Namespace(voice_provider='openai', voice=None, takes=None)
        ending = end_voice(self.profile, self.base)
        def fake(tasks, *_):
            for task in tasks:
                audio.wav(task['output'], np.full(audio.SR, .08))
            return len(tasks)
        remote.side_effect = fake
        plan = self.plan()
        self.assertEqual(len(tasks_for(plan, self.base, None)), 6)
        shots, voice, srt = record(self.data, self.profile, plan, self.base, args, ending=ending)
        self.assertEqual(voice['requests'], 6)
        self.assertEqual(srt.count(self.cfg['text']), 1)
        self.assertEqual(shots[-1]['end']-shots[-1]['start'], 90)
        self.assertEqual(shots[-1]['cues'][0]['start']-shots[-1]['start'], 10)
        self.assertGreaterEqual(shots[-1]['start']-shots[-2]['cues'][-1]['end'],
                                self.profile['gap']*30)
        mix = audio.decode(self.base/'voice.wav').copy()
        start = shots[-1]['cues'][0]['start']*audio.STEP
        np.testing.assert_allclose(mix[start:start+len(ending)], ending, atol=.0002)
        with patch.object(audio, 'decode', return_value=mix):
            sound_check(self.base/'movie.mp4', shots, ending)
            mix[start:] = 0
            self.assertRaisesRegex(ValueError, 'End voice', sound_check,
                                   self.base/'movie.mp4', shots, ending)
        replay = self.base/'replay'
        replay.mkdir()
        args.takes, args.voice_provider, args.voice = self.base/'takes.json', None, None
        again, voice, titles = record(self.data, self.profile, self.plan(), replay, args, ending=ending)
        self.assertEqual(voice['requests'], 0)
        self.assertEqual((shots, srt), (again, titles))
        self.assertEqual(digest(self.base/'voice.wav'), digest(replay/'voice.wav'))
        remote.assert_called_once()
