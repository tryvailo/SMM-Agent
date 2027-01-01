"""Complaint evidence must survive handoff without turning into a product test."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from tests.jtbd_fixture import reviewed

from campaign.__main__ import run
from campaign.brief import normalize
from trends.__main__ import save
from trends.collect import read


class ComplaintEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.profile = dict(name='Studio', market='GB', language='en', audience='Designers',
                            cta='Try it', topics=[dict(keyword='revision', proof='Restore copy')])
        save(self.root/'product.json', self.profile)
        self.day = datetime.now(timezone.utc).date()
        self.feedback = dict(date='2024-06-05', source='review 15', problem='Lost <draft>',
                             consequence='Repeat the work', scope='Single earlier report')
        self.slot = dict(format='comparison', topic='revision', competitor='Other', angle='Recover a draft',
                         complaint=self.feedback, comparison_max_age_days=30)
        self.brief = dict(product='Studio', content_type='advertising', formats=['comparison','product_demo'],
                          platforms=['instagram'], goal='installs', primary_kpi='First launch',
                          competitors=['Other'], videos=1, assignments=[self.slot])
        self.request = self.root/'request.json'
        self.home = self.root/'campaigns'/'trial'

    def plan(self):
        save(self.request, self.brief)
        p = run(self.root, 'plan', 'trial', self.request)
        self.sheet = read(Path(p['review_template']))
        self.card = self.sheet['cards'][0]
        self.card.update(jtbd=dict(reviewed(), alternative='Other'), verified=True, improvement='Zoom', support='Our own test at 00:04')
        for k in self.card['ratings']:
            self.card['ratings'][k] = [10, 'Verified demonstration']
        return p

    def handoff(self):
        save(self.home/'ad-review.json',self.sheet)
        run(self.root,'plan','trial')
        return run(self.root,'handoff','trial',slot=1,channel='instagram')

    def test_complaints_never_count_as_tests_or_social_performance(self):
        p = self.plan()
        for key in ('report','advertising'):
            html = Path(p[key]).read_text()
            self.assertIn('Lost &lt;draft&gt;',html)
            self.assertNotIn('Lost <draft>',html)
        pair = self.card['comparison']
        pair.update(official_source='Manual section 4',checked_on=str(self.day),tradeoff='Other handles teams')
        out = self.handoff()
        self.assertIn('complaint_review',out['assignment']['stages'])
        self.assertFalse(out['eligible_for_owner_selection'])
        self.assertEqual(out['idea_review']['ratings']['research']['points'],0)
        pair.update(date=str(self.day),conditions='Same task',product_source='A',competitor_source='review 15')
        self.assertFalse(self.handoff()['eligible_for_owner_selection'])
        pair['competitor_source']='Manual section 4'
        self.assertFalse(self.handoff()['eligible_for_owner_selection'])
        pair['competitor_source']='B'
        self.assertTrue(self.handoff()['eligible_for_owner_selection'])
        for key in ('checked_on','date'):
            pair[key]=str(self.day-timedelta(days=31))
            self.assertFalse(self.handoff()['eligible_for_owner_selection'])
            pair[key]=str(self.day-timedelta(days=30))
            self.assertTrue(self.handoff()['eligible_for_owner_selection'])
        pair['tradeoff']=''
        self.assertFalse(self.handoff()['eligible_for_owner_selection'])

    def test_optional_and_bound_to_slot(self):
        self.slot.pop('competitor')
        self.slot.pop('comparison_max_age_days')
        self.slot['format']='product_demo'
        self.plan()
        self.card['support']='review 15'
        self.assertFalse(self.handoff()['eligible_for_owner_selection'])
        self.card['support']='Actual product demo'
        self.assertTrue(self.handoff()['eligible_for_owner_selection'])
        self.feedback['source']='replacement review'
        save(self.home/'request.json',self.brief)
        self.assertEqual(run(self.root,'plan','trial')['stale_slots'],[1])

    def test_invalid_inputs(self):
        for value in ({},None,dict(self.feedback,date='2999-01-01'),dict(self.feedback,source=' '),
                      dict(self.feedback,date='not a date'),dict(self.feedback,author='personal details')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize(self.profile,dict(self.brief,assignments=[dict(self.slot,complaint=value)]))
        for days in (False,0,-1,'10'):
            with self.assertRaises(ValueError):
                normalize(self.profile,dict(self.brief,assignments=[dict(self.slot,comparison_max_age_days=days)]))
