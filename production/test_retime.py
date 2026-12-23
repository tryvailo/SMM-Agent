import unittest
import numpy as np
from production.engine.retime import match,features
from production.engine.audio import STEP


class Retiming(unittest.TestCase):
    def test_exact_excerpt_and_motion(self):
        source=np.random.default_rng(123).random((120,6))
        self.assertEqual(match(source,source[12:72]),list(range(12,72)))
        steps=np.diff(match(source,np.repeat(source[10:40],3,axis=0)))
        self.assertTrue(np.all((steps>=0)&(steps<=2)))
        for jump in (0,2):
            self.assertFalse(np.any((steps[1:]==jump)&(steps[:-1]==jump)))

    def test_mute_and_short_reel(self):
        with self.assertRaises(ValueError):
            features(np.zeros(STEP*12))
        with self.assertRaises(ValueError):
            match(np.ones((10,6)),np.ones((12,6)))
