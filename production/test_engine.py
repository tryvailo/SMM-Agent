import unittest
from pathlib import Path
import tempfile
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from engine.__main__ import plan
from engine.audio import asset,stamp,timed_cues,soundtrack,SR
from engine.picture import align


def example():
    blocks=[dict(track='VO',start=0,end=1,spoken='One two'),
            dict(track='CLIP',start=1,end=3,spoken='Script')]
    briefs=dict(name='Demo',items=[dict(variants=[dict(id='short-A',blocks=blocks)])])
    recipe=dict(scenes=[dict(kind='footage'),dict(kind='replay')])
    return briefs,recipe


class RenderTests(unittest.TestCase):
    def test_unknown_variant(self):
        b,r=example()
        with self.assertRaises(ValueError):plan(b,'missing',r)

    def test_timing(self):
        b,r=example()
        b['items'][0]['variants'][0]['blocks'][1]['start']=1.1
        with self.assertRaises(ValueError):plan(b,'short-A',r)
        self.assertEqual(stamp(61.75),'00:01:01,750')

    def test_no_swapping_demo_for_generated_voice(self):
        b,r=example()
        b['items'][0]['variants'][0]['blocks'][1]['track']='VO'
        with self.assertRaises(ValueError):plan(b,'short-A',r)

    def test_missing_asset_or_escape(self):
        with tempfile.TemporaryDirectory() as path:
            p=Path(path)
            for f in ['absent.mp4','..','/']:
                with self.assertRaises(ValueError):asset(p,f)

    def test_no_score_under_clip(self):
        b,r=example()
        blocks,cfg=plan(b,'short-A',r)
        x=soundtrack(blocks,cfg['scenes'],SR*3)
        self.assertTrue(np.any(x[:SR]))
        self.assertFalse(np.any(x[SR:]))

    def test_timed_text(self):
        b=dict(start=2,spoken='One. Two three.')
        cues=timed_cues(b,dict(split=1,breakAt=.75),2,3.5)
        self.assertEqual(cues,[(2,2.75,'One.'),(2.75,3.5,'Two three.')])

    def test_presenter_follows_forward_time(self):
        curve=np.cos(np.arange(80)/4)**2
        ids=align(curve,curve[:36],3,48)
        self.assertEqual((ids[0],ids[-1]),(3,48))
        self.assertTrue(np.all(np.diff(ids)>=0))
        self.assertTrue(np.all(np.diff(ids)<=3))

