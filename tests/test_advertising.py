from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from tests.jtbd_fixture import reviewed

from campaign.__main__ import run
from campaign.advertising import analyze_ads, assess_evidence, observations, patterns
from campaign.idea_score import assessment, evaluate, WEIGHTS
from trends.__main__ import save
from trends.collect import read

NOW = datetime(2026, 8, 20, tzinfo=timezone.utc)
SLOT = dict(slot=1, format='product_demo', topic='file recovery', angle='Lost a revision?', proof='Restore it')
TARGET = dict(channel='reels', missing=[], references=[])


def post(code, creator, lift, **kwargs):
    data = dict(id=code, creator=creator, brand='Editor', published='2026-08-17', format='Product demo',
                placement='organic', evidence='visual', opening='Open file history', confidence='screen',
                score=dict(ratio=lift), topics=['file recovery'], matches={}, treatments=['product_demo'],
                observations={})
    return dict(data, **kwargs)


def rate(card, value):
    card.update(jtbd=reviewed(), support='Demo, frame 23', improvement='Show the result sooner', verified=True,
                ratings={k:[value,'Evidence for '+k] for k in WEIGHTS if k!='research'})
    return card


class Advertising(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.brief = dict(product='Studio', market='GB', platforms=['tiktok','reels'], topics=['file recovery'])
        self.a = post('1','a',2)
        self.b = post('2','b',3)

    def points(self, *posts):
        return assess_evidence(SLOT, TARGET, posts, NOW)['points']

    def test_one_vote_per_creator_with_ordinary_examples_and_time_windows(self):
        low = post('3','a',0.3)
        rows = [self.a,self.b,low]
        g = patterns(rows,NOW)[0]
        self.assertEqual(g['supporters'],['b'])
        self.assertEqual((g['example'],g['counterexample']),('2','3'))
        self.assertEqual(self.points(*rows),6)
        self.assertEqual(self.points(self.a,dict(self.b,creator='a')),6)
        self.assertEqual(self.points(self.a,self.b),8)
        self.assertEqual(self.points(*(dict(r,confidence='matched_72h') for r in rows[:2])),10)
        self.b['published']='2026-07-01'
        self.assertEqual(self.points(self.a,self.b),6)
        self.assertEqual(len(patterns([self.a,self.b],NOW,7)[0]['supporters']),1)

    def test_only_verified_matching_evidence_votes(self):
        for change in [dict(placement='unknown'),dict(confidence='matched_72h'),dict(format='Other')]:
            self.assertEqual(self.points(self.a,dict(self.b,**change)),6)
        for change in [dict(placement='paid'),dict(evidence='caption'),dict(opening=None),
                       dict(topics=[],matches={'file recovery':['file']})]:
            self.assertEqual(self.points(dict(self.a,**change)),0)
        self.assertEqual(self.points(dict(self.a,topics=[],matches={'file recovery':['restore file']})),6)
        self.assertEqual(self.points(dict(self.a,treatments=[])),2)
        self.assertEqual(self.points(dict(self.a,score=None)),4)
        ev = assess_evidence(dict(SLOT,competitor='Someone else'),TARGET,[self.a],NOW)
        self.assertEqual(ev['examples'],[])

    def test_product_channel_binding_and_notes(self):
        context = {'reels':dict(creatives=[self.a,self.b])}
        plan = dict(as_of='2026-08-20',slots=[dict(SLOT,targets=[TARGET,dict(TARGET,channel='tiktok')])])
        ads = analyze_ads(self.folder,self.brief,plan,context,NOW)
        self.assertEqual([i['evidence']['points'] for i in ads['ideas']],[8,0])
        note = dict(platform='reels',id='1',brand='Editor',creator='a',treatments=['before_after'],
                    locator='Demo, frame 7',visual_hook='Missing file')
        path = self.folder/'ad-observations.json'
        save(path,dict(self.brief,records=[note]))
        ads = analyze_ads(self.folder,self.brief,plan,context,NOW)
        r = ads['channels']['reels']['posts']['1']
        self.assertEqual(r['observations'],{'visual_hook':'Missing file'})
        self.assertEqual(ads['ideas'][0]['evidence']['points'],6)
        for change in [dict(market='XX'),dict(product='Other'),dict(records=[note,note]),
                       dict(records=[dict(note,creator='b')]),dict(records=[dict(note,treatments=['quiz'])])]:
            data = dict(self.brief,records=[note])
            save(path,dict(data,**change))
            with self.assertRaises(ValueError):
                observations(self.folder,self.brief,{('reels','1'):self.a})

    def test_jtbd_overrides_perfect_scores_and_holds_legacy_cards(self):
        card = rate({}, 10)
        def verdict(fields):
            evaluation = assessment(dict(card, jtbd=fields), '2026-08-20')
            return evaluate(SLOT, TARGET, dict(points=10,reason='Replicated'), evaluation)
        for key in reviewed():
            partial = reviewed()
            del partial[key]
            self.assertEqual(verdict(partial)['decision'], 'verify', key)
        for fields in [None, dict(reviewed(), alternative_source=card['support'])]:
            self.assertEqual(verdict(fields)['decision'], 'verify')
        for fields in [dict(reviewed(), interchangeable='false'), dict(reviewed(), checked_on='2999-01-01'),
                       dict(reviewed(), approved=True), []]:
            with self.assertRaises(ValueError):
                verdict(fields)
        result = verdict(dict(reviewed(), interchangeable=True))
        self.assertEqual((result['decision'], result['score']), ('rework', 10))
        self.assertTrue(result['blockers'])
        self.assertEqual(verdict(reviewed())['decision'], 'shortlist')

    def test_threshold_and_blockers_override_total(self):
        card = rate({},8)
        review = assessment(card, '2026-08-20')
        ev = dict(points=8,reason='Two authors')
        self.assertEqual(sum(WEIGHTS.values()),100)
        self.assertEqual(evaluate(SLOT,TARGET,ev,review)['decision'],'shortlist')
        self.assertEqual(evaluate(SLOT,TARGET,dict(ev,points=6),review)['decision'],'rework')
        for slot, target, rating in [(dict(SLOT,angle=''),TARGET,review),(dict(SLOT,proof=''),TARGET,review),
                                     (SLOT,TARGET,dict(review,verified=False)),
                                     (SLOT,dict(TARGET,missing=['Missing trend']),review)]:
            self.assertEqual(evaluate(slot,target,ev,rating)['decision'],'verify')
        for bad in [[True,'Reason'],[11,'Reason'],[5,''],[3]]:
            with self.assertRaises(ValueError):
                assessment(dict(card,ratings=dict(card['ratings'],hook=bad)),'2026-08-20')
        with self.assertRaises(ValueError):
            assessment(dict(card,ratings=dict(card['ratings'],research=[10,'Trust me'])),'2026-08-20')

    def test_review_to_handoff_and_stale_or_tampered_output(self):
        save(self.folder/'product.json',dict(name='Studio',market='GB',language='en',audience='Designers',
                                              cta='Install',topics=[dict(keyword='file recovery',proof='Restore it')]))
        source = self.folder/'input.json'
        rows = [dict(topic=SLOT['topic'],angle='<script>Ask</script>',format=fmt) for fmt in
                ('product_demo','comparison','trend_adaptation','before_after')]
        config = dict(self.brief,goal='installs',primary_kpi='First launch',content_type='advertising',
                      competitors=['Editor'],formats=[r['format'] for r in rows],videos=4,assignments=rows)
        save(source,config)
        output = run(self.folder,'plan','test',source)
        self.assertEqual(output['idea_decisions'],dict(unassessed=8))
        home = Path(output['request']).parent
        review = read(Path(output['review_template']))
        for card in review['cards']:
            rate(card,10 if card['slot']<4 else 6)
        save(home/'ad-review.json',review)
        def select(n):
            return run(self.folder,'handoff','test',slot=n,channel='instagram')
        with self.assertRaisesRegex(ValueError,'No current plan'):
            select(1)
        ready = run(self.folder,'plan','test')
        self.assertEqual(ready['idea_decisions'],dict(shortlist=2,verify=4,rework=2))
        self.assertEqual(ready,run(self.folder,'plan','test'))
        self.assertNotIn('<script>',Path(ready['advertising']).read_text())
        self.assertTrue(select(1)['eligible_for_owner_selection'])
        self.assertFalse(select(1)['production_allowed'])
        self.assertEqual(select(4)['next_action'],'revise_idea')
        self.assertEqual(ready['needs_evidence'],[2,3])
        pair = dict(date='2999-01-01',conditions='Same input',product_source='Demo A',competitor_source='Demo B')
        review['cards'][1]['comparison']=pair
        save(home/'ad-review.json',review)
        with self.assertRaisesRegex(ValueError,'future'):
            run(self.folder,'plan','test')
        pair.update(date='2025-01-01', checked_on='2025-01-01', official_source='Manual §2',
                    tradeoff='The other editor supports shared drafts.')
        save(home/'ad-review.json',review)
        run(self.folder,'plan','test')
        self.assertIn('same alternative', ' '.join(select(2)['idea_review']['blockers']))
        review['cards'][1]['jtbd']['alternative']='Editor'
        save(home/'ad-review.json',review)
        rows[0]['angle']='Different angle'
        save(home/'request.json',config)
        updated=run(self.folder,'plan','test')
        self.assertEqual(updated['stale_slots'],[1])
        self.assertEqual(select(1)['next_action'],'complete_assessment')
        self.assertEqual(select(2)['next_action'],'request_owner_selection')
        self.assertEqual(select(3)['next_action'],'verify_sources')
        Path(updated['advertising']).write_text('edited')
        with self.assertRaisesRegex(ValueError,'changed'):
            select(2)
