import unittest

from campaign.experiment import screen, compare
from campaign.experiment_page import page


class Experiment(unittest.TestCase):
    def test_grid_selects_three_single_changes(self):
        matrix=screen(['Is this right?','Check before sending.','One last look.'],
                      ['Start here.','Try it now.'],9,'paper')
        self.assertEqual(len(matrix),12)
        self.assertEqual([r['factors'] for r in matrix if r['decision']=='test'],
                         [['cta'],['visual'],['hook']])
        self.assertEqual(sum(r['decision']=='reserve' for r in matrix),1)
        self.assertTrue(all(len(r['factors'])>1 for r in matrix if r['decision']=='multiple changes'))

    def test_reject_duplicate_and_unbounded_copy(self):
        for hooks in (['One','One!'],['One','two '*20],['One','two',None]):
            with self.assertRaises(ValueError):
                screen(hooks,['Try it','Go'],5,'paper')
        with self.assertRaises(ValueError):
            screen(['one','two'],['Try it','Try it!'],5,'paper')
        with self.assertRaises(ValueError):
            screen(['one','two'],['Try it','Go'],29,'paper')

    def test_no_false_winner_and_escape_untrusted_text(self):
        def report(quality,click,opening=6,blockers=None):
            return dict(score=quality,passed=quality>=8,blockers=blockers or [],criteria={
                k:dict(score=v,note='<script>untrusted</script>')
                for k,v in [('click',click),('retention',8),('hook',opening)]})
        cases=dict(control=report(8,6),hook=report(9,7),cta=report(7,9,4),visual=report(9,9,6,['bad']))
        result=compare(cases)
        self.assertEqual(result['status'],'held')
        self.assertTrue(result['opening_check']['different'])
        for row in result['rows']:
            row.update(path='test',closing_at=10,seconds=15)
        html=page(dict(visual='paper',kpi='downloads',grid=[],endings=['One','Two']),result)
        self.assertNotIn('<script>untrusted',html)
        self.assertIn('Same opening',html)
        cases.update(hook=report(8,8),cta=report(8,8))
        self.assertEqual(compare(cases)['status'],'tie')
        cases.update(cta=report(8,9))
        self.assertEqual(compare(cases)['winner'],'cta')
        del cases['control']
        with self.assertRaises(ValueError):
            compare(cases)
