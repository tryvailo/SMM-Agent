import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import numpy as np
from production.engine.audio import produce, wav, SR
from production.engine.picture import renderer
from production.engine.__main__ import plan, encode, verify
from production.frames import brand_hits


class GenericProduction(unittest.TestCase):
    def test_literal_aliases_only(self):
        self.assertEqual(brand_hits("One+ and Two", ["One+", "One.", "one+"]), ["one+"])
        self.assertEqual(brand_hits("One+ and Two", []), [])

    def test_disallow_external_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                renderer(Path(temp), {'scenes':[{'kind':'custom'}]})

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and
                         Path('/System/Library/Fonts/SFNS.ttf').exists(), 'needs local video tools on macOS')
    def test_recorded_video_without_brand_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            out=root/'out'
            out.mkdir()
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=navy:s=180x320:r=30:d=1',
                            '-threads','1',str(root/'background.mp4')],check=True)
            wav(root/'voice-b.wav',.15*np.sin(np.arange(SR//4)*.08))
            recipe=json.loads((Path(__file__).parents[1]/'templates/recipe.json').read_text())
            recipe['scenes'][0]['recordingByVariant']['intro-B']='voice-b.wav'
            blocks=[]
            for i,s in enumerate(recipe['scenes']):
                s['bg']='background.mp4'
                if i:s['recording']='voice-b.wav'
                blocks.append(dict(start=i*.5,end=(i+1)*.5,track='VO',spoken='Try',overlay='Visit'))
            variant=dict(id='intro-B',blocks=blocks)
            blocks,cfg=plan(dict(name='Generic',items=[dict(variants=[variant])]),variant['id'],recipe)
            self.assertIsNone(renderer(root,cfg))
            signal=produce(blocks,cfg,root,root/'no-model',root,out)
            encode(blocks,cfg,root,signal,root,out)
            self.assertEqual(verify(out/'video.mp4',1.5)['frames'],45)
            self.assertIn('Try',(out/'subtitles.srt').read_text())

