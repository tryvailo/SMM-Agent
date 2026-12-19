import unittest
from production.audience import RUBRIC, score


def sample():
    return {k:dict(score=8, note='Evidence') for k in [*RUBRIC, 'pace','muted']}


class AudienceTest(unittest.TestCase):
    def test_boundary(self):
        scores=sample()
        self.assertEqual(score(scores,[]),(8,True))
        scores['click']['score']=7
        self.assertEqual(score(scores,[]),(7.9,False))

    def test_blockers(self):
        self.assertEqual(score(sample(),['Missing voice']),(8,False))

    def test_invalid(self):
        for value in [None, '9', 8.2, True, -1, 11]:
            scores=sample()
            scores['pain']['score']=value
            with self.assertRaises(ValueError):
                score(scores,[])
        missing=sample()
        del missing['hook']
        with self.assertRaises(ValueError):
            score(missing,[])


    def test_end_card_ocr(self):
        from unittest.mock import Mock, patch
        from production.audience import end_text
        frame = Mock()
        with patch('production.audience.ocr',side_effect=['', 'one.example']):
            self.assertEqual(end_text(frame), ['', 'one.example'])
        with patch('production.audience.ocr',side_effect=['', '', 'Get the app', 'two.example']):
            self.assertEqual(end_text(frame), ['Get the app', 'two.example'])
        with patch('production.audience.ocr',return_value=''):
            self.assertEqual(end_text(frame), ['', ''])
