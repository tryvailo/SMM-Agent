import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from production.engine import performance
from production.engine.audio import wav, SR
from production.engine.__main__ import previous_cut


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.driver = self.path/'narration.wav'
        self.voice = self.path/'voice.wav'
        wav(self.voice, np.full(SR, .25))
        self.blocks = [dict(start=0, end=.25, track='VO'),
                       dict(start=.25, end=.5, track='CLIP'),
                       dict(start=.5, end=.75, track='NAT'),
                       dict(start=.875, end=1, track='VO')]

    def test_speaker_only_in_real_time(self):
        self.assertEqual(performance.drive(self.path,self.driver,self.blocks), 1)
        with wave.open(str(self.driver),'rb') as f:
            a = np.frombuffer(f.readframes(f.getnframes()),'<i2')
        self.assertEqual(len(a),SR)
        self.assertTrue(a[:SR//4].all())
        self.assertFalse(a[SR//4:7*SR//8].any())
        self.assertTrue(a[7*SR//8:].all())
        with self.assertRaises(ValueError):
            performance.drive(self.path,self.driver,self.blocks[1:3])

    def test_recipe_cannot_enable_network_on_a_cache_miss(self):
        (self.path/'photo.png').write_bytes(b'portrait')
        cfg = dict(performance=dict(portrait='photo.png',emotion='neutral',seed=14,headMotion=.78,
                                    allow_download=True))
        with patch.object(performance, 'generate', side_effect=AssertionError) as generate:
            with self.assertRaisesRegex(ValueError, 'local avatar'):
                performance.prepare(cfg,self.path,self.path,self.blocks)
            generate.assert_not_called()

    def test_cache_requires_current_voice_settings_and_complete_frames(self):
        performance.drive(self.path,self.driver,self.blocks)
        host = self.path/'host.mp4'
        host.write_bytes(b'fixture')
        photo = self.path/'photo.png'
        photo.write_bytes(b'portrait')
        manifest = self.path/'sync.json'
        opts = dict(emotion='neutral',seed=14,headMotion=.78)
        sha = performance.sha
        data = dict(engineHash=performance.ENGINE,sourceVoice=sha(self.voice),host=sha(host),
                    face=sha(photo),narration=sha(self.driver),seconds=1,frames=25,**opts)
        def check():
            return performance.validate(self.path,photo,self.voice,self.driver,opts,1)
        manifest.write_text(json.dumps(data))
        self.assertEqual(check(),data)
        for k,v in [('frames',22),('sourceVoice','old'),('narration','other'),('seed',99),('face','wrong')]:
            with self.subTest(key=k),self.assertRaises(ValueError):
                manifest.write_text(json.dumps({**data,k:v}))
                check()
        manifest.write_text(json.dumps(data))
        host.write_bytes(b'changed')
        with self.assertRaises(ValueError):check()

    def test_previous_cut_must_be_same_story_and_intact(self):
        run = self.path/'old'
        run.mkdir()
        video = run/'video.mp4'
        video.write_bytes(b'old bytes')
        digest = performance.sha(video)
        (run/'timeline.json').write_text(json.dumps(dict(week='2026-12-21',variant='story-A',sha256=digest)))
        self.assertEqual(previous_cut(self.path,'old','story-A','2026-12-21'),dict(run='old',sha256=digest))
        for name,variant,week in [('../old','story-A','2026-12-21'),('old','story-B','2026-12-21'),('old','story-A',None)]:
            with self.assertRaises(ValueError):previous_cut(self.path,name,variant,week)
        video.write_bytes(b'changed')
        with self.assertRaises(ValueError):previous_cut(self.path,'old','story-A','2026-12-21')

