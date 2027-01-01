from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from campaign.__main__ import run
from campaign.brief import DIRECTIONS, FORMATS, GOALS, normalize
from campaign.router import MEASUREMENT, METHODS, route
from trends.__main__ import save
from trends.collect import read


class Campaign(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.product = dict(name='Workshop', market='GB', language='en', audience='Designers',
                            cta='Try Workshop', restrictions='No client files',
                            topics=[dict(keyword='revision', proof='Show two versions')])
        save(self.folder/'product.json', self.product)
        self.request = dict(product='Workshop', goal='product_sales', content_type='advertising',
                            formats=['comparison','product_demo','trend_adaptation'], competitors=['Other'],
                            excluded_formats=['quiz','archive_story'], videos=3, primary_kpi='Paid licenses',
                            platforms=['tiktok','instagram'])
        self.file = self.folder/'input.json'
        save(self.file, self.request)

    def test_incomplete_stops_before_any_analysis(self):
        with patch('campaign.router.analyze', side_effect=AssertionError):
            init = run(self.folder,'init','one')
            self.assertEqual(init['status'],'needs_input')
            self.assertIn('content_type',init['questions'])
            self.assertEqual(read(Path(init['request']))['audience'], 'Designers')
            self.assertFalse(list(self.folder.glob('campaigns/*/*/route.json')))
            with self.assertRaises(ValueError):
                run(self.folder,'init','one')
            b, q = normalize(self.product,dict(self.request,competitors=[]))
            self.assertIsNone(b)
            self.assertIn('competitors',q)

    def test_advertising_with_no_data_remains_advertising(self):
        item = run(self.folder,'plan','one',self.file)
        plan = read(Path(item['route']))
        self.assertEqual(plan['engine'],'sales')
        self.assertEqual(item['channels'],['tiktok','reels'])
        self.assertEqual(item['needs_evidence'],[1,3])
        self.assertEqual([s['format'] for s in plan['slots']],self.request['formats'])
        self.assertTrue({'archive_selection','round_design'}.isdisjoint(plan['stages']))
        self.assertFalse(plan['production_allowed'])
        self.assertEqual(run(self.folder,'plan','one'),item)
        handoff = run(self.folder,'handoff','one',slot=2,channel='instagram')
        self.assertEqual(handoff['assignment']['targets'],[
            dict(channel='reels',state='review',missing=[],references=[])])
        for path in ['jobs','renders','metrics','direction.json','production','trends']:
            self.assertFalse((self.folder/path).exists())
        self.assertEqual(read(self.folder/'product.json'), self.product)

    def test_one_method_and_scoped_requirements(self):
        plan = run(self.folder,'plan','one',self.file)
        route = read(Path(plan['route']))
        handoff = run(self.folder,'handoff','one',slot=2,channel='tiktok')
        for result in (plan,route,handoff):
            self.assertEqual(result['methodology_version'],'1.2')
            self.assertEqual(result['review_scope'],'private_campaign')
            self.assertEqual(result['stages'],route['stages'])
            self.assertIn('keyword_research',result['optional_stages'])
            self.assertTrue(set(result['stages']).isdisjoint(result['optional_stages']+result['after_publication']))
            self.assertEqual(result['after_publication'],['attribution','next_decision'])
            self.assertEqual(result['stages'][-1],'owner_cut_review')
            self.assertFalse(result['production_allowed'])
        self.assertEqual([s['stages'] for s in route['slots']], [['comparison_evidence'],[],['validate_trend']])
        self.assertEqual(handoff['assignment']['stages'],[])
        html = Path(plan['report']).read_text()
        self.assertEqual(html.count('class="hold">Needs evidence</strong>'), 2)
        for title in ('METHOD 1.2','Required for every assignment','Required for this format',
                      'Optional tools','Only after a confirmed publication'):
            self.assertIn(title,html)

    def test_route_coverage_and_stop_conditions(self):
        for direction,formats in DIRECTIONS.items():
            for fmt in formats:
                raw = dict(self.request,content_type=direction,formats=[fmt],videos=1,
                           topics=['revision'],excluded_formats=[],goal='engagement',primary_kpi='Saves')
                brief,_ = normalize(self.product,raw)
                plan = route(self.folder,self.product,brief)
                self.assertIn('owner_plan_review',plan['stages'])
                self.assertEqual('jobs_to_be_done' in plan['stages'], plan['engine']=='sales')
                self.assertEqual(plan['after_publication'][0],'audience_metrics')
                self.assertEqual(len(set(plan['stages'])),len(plan['stages']))
                self.assertEqual('local_production' in plan['stages'],plan['engine']!='editor_brief')
                self.assertEqual('quality_review' in plan['stages'],plan['engine'] in ('sales','editorial'))
                self.assertEqual('creative_experiment' in plan['optional_stages'],plan['engine']=='sales')
                self.assertEqual(plan['review_scope']=='local_calendar', direction=='editorial')
                self.assertEqual(plan['review_scope']=='private_companion', direction=='interactive')
                translated = route(self.folder,self.product,dict(brief,language='fr'))
                self.assertNotIn('local_production',translated['stages'])
                self.assertEqual(translated['review_scope'],'brief_only')

    def test_conflicts_and_unknown_fields_fail_closed(self):
        for bad in [dict(formats=['quiz']), dict(formats=['archive_story']),
                    dict(formats=['other']), dict(formats=['comparison'],excluded_formats=['comparison']),
                    dict(platforms=['reels','instagram']), dict(platforms=['other']), dict(videos=True),
                    dict(videos=0), dict(videos=101), dict(content_type='other'), dict(goal='other'),
                    dict(publish=True), dict(assignments=[]), dict(product='Another'),
                    dict(videos=1,assignments=[dict(topic='revision',format='quiz')]),
                    dict(videos=1,assignments=[dict(topic='revision',format='comparison',competitor='Wrong')])]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                normalize(self.product,dict(self.request,**bad))
        with self.assertRaises(ValueError):
            normalize(dict(self.product,editorialOnly=True),self.request)

    def test_different_directions_in_same_workspace(self):
        self.assertEqual(set(METHODS),FORMATS)
        self.assertEqual(set(MEASUREMENT),set(GOALS))
        with patch('campaign.router.analyze',side_effect=AssertionError):
            for name,engine,step in [('interactive','reels.py','answer_check'),
                                     ('editorial','editorial','archive_selection'),
                                     ('educational','editor_brief','audience_question'),
                                     ('storytelling','editor_brief','story_structure')]:
                data = dict(product='Workshop',goal='engagement',content_type=name,topics=['History'],
                            primary_kpi='Saves',formats=list(DIRECTIONS[name]),platforms=['instagram'],videos=1)
                save(self.file,data)
                output = run(self.folder,'plan',name,self.file)
                plan = read(Path(output['route']))
                self.assertIn(step,plan['stages'])
                self.assertEqual(output['engine'],engine)
                self.assertNotIn('competitors',plan['stages'])
                self.assertNotIn('advertising',output)
                self.assertFalse(Path(output['route']).with_name('advertising.json').exists())
                self.assertEqual(read(Path(output['brief']))['cta'],'')
                self.assertEqual(output['needs_evidence'],[1] if name=='editorial' else [])

    def test_selected_proof_and_safe_output(self):
        row = dict(topic='revision',format='product_demo',angle='<script>run()</script>',proof='Use sample B')
        save(self.file,dict(self.request,videos=1,assignments=[row],goal='installs',primary_kpi='Downloads'))
        out = run(self.folder,'plan','one',self.file)
        self.assertNotIn('<script>',Path(out['report']).read_text())
        result = run(self.folder,'handoff','one',slot=1,channel='tiktok')
        self.assertEqual(result['assignment']['proof'],'Use sample B')
        self.assertIn('installation',result['measurement'])
        self.assertEqual(result['brief']['product_restrictions'],self.product['restrictions'])

    def test_stale_or_changed_plan_cannot_be_selected(self):
        output = run(self.folder,'plan','one',self.file)
        save(Path(output['request']),dict(self.request,platforms=['instagram']))
        with self.assertRaisesRegex(ValueError,'No current plan'):
            run(self.folder,'handoff','one',slot=1,channel='reels')
        with self.assertRaises(ValueError):
            run(self.folder,'plan','one',self.file)
        updated = run(self.folder,'plan','one')
        self.assertNotEqual(updated['revision'],output['revision'])
        for slot, channel in [(2,'tiktok'),(0,'instagram'),(4,'instagram')]:
            with self.assertRaises(ValueError):
                run(self.folder,'handoff','one',slot=slot,channel=channel)
        save(Path(updated['route']),dict(production_allowed=True))
        with self.assertRaisesRegex(ValueError,'changed'):
            run(self.folder,'handoff','one',slot=1,channel='reels')

    def test_subject_and_channel_isolation(self):
        b,_ = normalize(self.product,self.request)
        signals = [dict(creator=c,topics=['revision'],format='contrast',placement='organic',url=c)
                   for c in ('a','a','b')]
        def sample(folder,channel,now):
            return dict(signals=signals if channel=='tiktok' else signals[:2])
        with patch('campaign.router.research',sample):
            targets = route(self.folder,self.product,b)['slots'][2]['targets']
            self.assertEqual([t['state'] for t in targets],['review','needs_evidence'])
            signals[-1]['topics'] = ['unrelated']
            self.assertEqual(route(self.folder,self.product,b)['slots'][2]['targets'][0]['state'],'needs_evidence')
        with patch('campaign.router.research',side_effect=AssertionError):
            self.assertFalse(route(self.folder,self.product,dict(b,market='US'))['research'])

    def test_cross_product_and_link_guards(self):
        for bad in ('../x','..','A','a/b'):
            with self.assertRaises(ValueError):
                run(self.folder,'init',bad)
        save(self.file,dict(self.request,product='Elsewhere'))
        with self.assertRaises(ValueError):
            run(self.folder,'plan','one',self.file)
        (self.folder/'campaigns'/'link').symlink_to(self.folder)
        with self.assertRaises(ValueError):
            run(self.folder,'init','link')
        self.assertFalse((self.folder/'request.json').exists())
