import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image

from production.engine import audio
from production.reel_audit import srt_for
from production.reel_cut import record
from production.reel_montage import layout
from production.reel_plan import validate, schedule
from production.reel_voice import boundaries, digest, space, reuse

ROOT = Path(__file__).resolve().parents[1]


class Montage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = json.loads((ROOT/'examples/reels/quiz.json').read_text())
        self.p = json.loads((ROOT/'templates/archive-reel.json').read_text())
        self.p['montage'] = dict(music=.008)
        self.scene = self.data['scenes'][0]
        self.timeline = schedule(self.data, self.p)
        img = Image.new('RGB', (600, 400), 'blue')
        img.paste('red', (0, 0, 300, 400))
        img.save(self.root/'map.png')

    def check(self):
        validate(self.data, self.p, self.root)
        return layout(self.data, self.p, self.root, self.timeline[0])

    def test_plan_pan_and_spoiler_boundary(self):
        self.scene['layers'] = [dict(image='map.png', crop=[0, 0, 300, 400], fit='cover',
                                     to=[1.1, .5, .7])]
        self.scene['proofLayers'] = [dict(image='map.png', crop=[300, 0, 600, 400], fit='cover')]
        render, ticks = self.check()
        for tick in ticks:
            self.assertEqual(render(tick).getpixel((537, 603)), (255, 0, 0))
        proof, _ = layout(self.data, self.p, self.root, self.timeline[1])
        self.assertEqual(proof(0).getpixel((537, 603)), (0, 0, 255))
        self.scene['layers'] = [{'image':'map.png', 'fit':'cover',
                                 'from':[3, 0, .5], 'to':[3, 1, .5]}]
        render, ticks = self.check()
        self.assertNotEqual(render(0).getpixel((537, 603)), render(max(ticks)).getpixel((537, 603)))

    def test_reject_bad_inputs_before_voice(self):
        for bad in [dict(box=[1, 0, 1080, 500]), dict(crop=[0, 0, 601, 400]),
                    dict(span=[0, .05]), dict(span=[.35, 1]), dict(to=[1, -1, 0]),
                    dict(typo=1), dict(image='../map.png')]:
            self.scene['layers'] = [{'image':'map.png', **bad}]
            with self.subTest(layer=bad), self.assertRaises(ValueError):
                self.check()
        self.scene['layers'] = [{'image':'map.png'}]
        del self.p['montage']
        self.assertRaises(ValueError, self.check)

    def test_supplementary_image_credit(self):
        self.scene['layers'] = [dict(image='map.png', source='map')]
        with self.assertRaisesRegex(ValueError, 'layer source'):
            self.check()
        self.data['sources']['map'] = dict(self.data['sources']['1'], credit='Museum archive')
        self.check()
        self.data['sources']['map']['verified'] = False
        with self.assertRaisesRegex(ValueError, 'evidence'):
            self.check()

    def test_speech_is_not_resampled_or_cut(self):
        signal = np.r_[np.full(22000, .1), np.zeros(4000*2), np.full(22000, -.1)]
        mark = boundaries(signal, ['First.', 'Next.'])
        new, _ = space(signal, ['First.', 'Next.'], mark, .65)
        self.assertGreater(len(new), len(signal))
        np.testing.assert_array_equal(signal[signal != 0], new[new != 0])
        self.assertRaises(ValueError, boundaries, signal, ['First.', 'Next.'], [2])

    def test_early_clue_and_minimum_proof(self):
        self.scene['layers'] = [{'image': 'map.png', 'span': [.5, 1]}]
        with self.assertRaisesRegex(ValueError, 'visible'):
            self.check()
        self.scene['proofLayers'] = [{'image': 'map.png', 'span': [0, .6]}]
        with self.assertRaisesRegex(ValueError, 'short'):
            layout(self.data, self.p, self.root, self.timeline[1])

    def test_unsafe_or_stale_take(self):
        path = self.root/'a.wav'
        audio.wav(path, np.ones(audio.SR)*.07)
        sheet = self.root/'takes.json'
        row = dict(text='Same', sha256=digest(path), file='a.wav')
        task = dict(text='Same', output=self.root/'copy.wav')
        for change in [dict(text='Other'), dict(sha256='0'), dict(file='../a.wav')]:
            sheet.write_text(json.dumps(dict(provider='local', voice='demo', takes=[{**row, **change}])))
            with self.assertRaises(ValueError):
                reuse(sheet, [task])
            self.assertFalse(task['output'].exists())

    @patch('production.reel_voice.narration.available', return_value=True)
    @patch('production.reel_voice.narration.remote')
    def test_group_and_replay_without_provider(self, remote, available):
        args = argparse.Namespace(voice_provider='openai', voice=None, takes=None)
        def synth(tasks, *unused):
            for task in tasks:
                samples = np.arange(audio.SR*4)/audio.SR
                audio.wav(task['output'], .12*np.sin(440*2*np.pi*samples))
            return len(tasks)
        remote.side_effect = synth
        self.scene['speech'].append('Look twice.')
        shots, voice, srt = record(self.data, self.p, schedule(self.data, self.p), self.root, args)
        self.assertEqual(voice['requests'], 6)
        self.assertEqual(remote.call_args.args[0][0]['text'], ' '.join(self.scene['speech']))
        self.assertEqual(srt, srt_for(shots))
        with wave.open(str(self.root/'voice.wav')) as f:
            for sh in shots:
                if 'timer' in sh or not sh['cues']:
                    start = sh.get('timer', sh['start'])
                    f.setpos(start*audio.STEP)
                    self.assertFalse(any(f.readframes((sh['end']-start)*audio.STEP)))
        replay = self.root/'again'
        replay.mkdir()
        args.voice_provider = args.voice = None
        args.takes = self.root/'takes.json'
        again, v, _ = record(self.data, self.p, schedule(self.data, self.p), replay, args)
        self.assertEqual(v['requests'], 0)
        self.assertEqual(shots, again)
        self.scene['speech'] = [' '.join(self.scene['speech'])]
        with self.assertRaisesRegex(ValueError, 'split changed'):
            record(self.data, self.p, schedule(self.data, self.p), replay, args)
        remote.assert_called_once()
        available.assert_called_once()
