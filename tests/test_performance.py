import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from ops.watch_feed import fetch
from trends.discovery import lookup, run, targets
from trends.performance import screen
from trends.storage import read, save


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.rows = []
        for i in range(13):
            pid = str(900000000000+i)
            self.rows.append(dict(id=pid, platform='tiktok', creator='studio', placement='unknown',
                                  published=(self.now-timedelta(days=i+4)).isoformat(),
                                  measured=self.now.isoformat(), provider='public profile',
                                  views=6000 if i == 0 else 2000, likes=100 if i == 0 else 50,
                                  url='https://www.tiktok.com/@studio/video/'+pid, caption='A saved draft'))
        self.row = self.rows[0]

    def assess(self, rows=None):
        return screen(self.rows if rows is None else rows, self.now, ['tiktok','reels'],
                      {('tiktok',self.row['id'])})

    def test_window_keeps_older_baselines_and_rejects_ambiguous_cutoff(self):
        rows=[dict(r,published=(self.now-timedelta(days=i+89)).date().isoformat())
              for i,r in enumerate(self.rows)]
        self.assertEqual(self.assess(rows)['recent']['tiktok'],0)
        def quarter(items):
            return screen(items,self.now,['tiktok'],{('tiktok',self.row['id'])},days=90)
        self.assertEqual(len(quarter(rows)['shortlist']),1)
        self.assertEqual(quarter(rows+[dict(rows[-1],id='extra')])['held'][0]['status'],'ambiguous_order')
        with self.assertRaises(ValueError):
            screen(rows,self.now,['tiktok'],set(),days=91)

    def test_rounded_totals_must_survive_conservative_check(self):
        rows=[dict(r,views_margin=100) for r in self.rows]
        self.assertEqual(self.assess(rows)['held'][0]['status'],'rounding_uncertainty')
        rows[0]['views']=6400
        hit,=self.assess(rows)['shortlist']
        self.assertEqual(hit['comparisons']['views']['lower_ratio'],3)
        rows[1]['placement']='partner'
        self.assertEqual(self.assess(rows)['held'][0]['status'],'incomplete_history')

    def test_ninety_day_report_and_verified_collaboration(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            profile=dict(name='Paper',market='GB')
            save(folder/'product.json',dict(profile,topics=[dict(keyword='saved draft')]))
            rows=[dict(r,platform='reels',url='https://www.instagram.com/reel/'+r['id']+'/',
                       published=(self.now-timedelta(days=45+i)).isoformat())
                  for i,r in enumerate(self.rows)]
            dest=folder/'trends'/'discovery'
            dest.mkdir(parents=True)
            save(folder/'trend-sources.json',{'posts':[dict(rows[0],creator='author')]})
            save(dest/'profile-sample.json',dict(profile=profile,rows=rows))
            with self.assertRaises(ValueError):
                run(folder,days=90)
            rows[0]['coauthor']='author'
            save(dest/'profile-sample.json',dict(profile=profile,rows=rows))
            self.assertEqual(run(folder)['breakouts'],0)
            result=run(folder,days=90)
            self.assertEqual((result['month'],result['window_matches'],result['breakouts']),(0,13,1))
            self.assertIn('last 90 days',Path(result['report']).read_text())
            self.assertEqual(read(dest/'shortlist.json')['shortlist'][0]['coauthor'],'author')
            with self.assertRaises(ValueError):
                run(folder,days=75)

    def test_deduplicates_and_uses_two_distinct_medians(self):
        result=self.assess(list(reversed(self.rows))+[self.row])
        self.assertEqual(result['indexed'],13)
        hit,=result['shortlist']
        self.assertEqual(hit['comparisons']['views']['ratio'],3)
        self.assertEqual(hit['comparisons']['likes']['ratio'],2)
        self.assertEqual(hit['baseline_ids'],[r['id'] for r in self.rows[1:]])
        with self.assertRaises(ValueError):
            self.assess(self.rows+[dict(self.row,likes=42)])

    def test_no_quota_filling_with_one_like_missing_counts_paid_or_stale(self):
        for update in [dict(likes=1,views=1000000),dict(likes=None),dict(views=None),
                       dict(placement='paid'),dict(views=5999),dict(likes=99),
                       dict(published=(self.now-timedelta(hours=71)).isoformat()),
                       dict(measured=(self.now-timedelta(days=8)).isoformat())]:
            with self.subTest(update=update):
                self.assertFalse(self.assess([dict(self.row,**update)]+self.rows[1:])['shortlist'])

    def test_never_borrow_a_different_creator_channel_or_search_card(self):
        for update in [dict(creator='other'),dict(platform='reels'),dict(provider='public search'),
                       dict(placement='paid'),dict(likes=None),dict(published=self.row['published'])]:
            with self.subTest(update=update):
                self.assertFalse(self.assess(self.rows[:-1]+[dict(self.rows[-1],**update)])['shortlist'])
        self.assertFalse(self.assess([self.row]+[dict(r,likes=0) for r in self.rows[1:]])['shortlist'])

    def test_profile_collection_preserves_native_likes(self):
        sample='{"id":"900000000000","likes":170,"views":6500,"shares":3,"comments":8}'
        with patch('ops.watch_feed.command',return_value=sample):
            row,=fetch('tiktok','studio')
        self.assertEqual((row['likes'],row['comments'],row['shares']),(170,8,3))

    def test_hidden_reel_still_occupies_a_baseline_slot(self):
        data=dict(code='abcde',user={'username':'creator'},product_type='clips',like_count=201)
        html='<script type="application/json">'+json.dumps(data)+'</script>\n200'
        with patch('ops.watch_feed.command',return_value=html):
            row,=lookup('reels','creator')
        self.assertIsNone(row['views'])
        self.assertEqual(row['likes'],201)

    def test_selected_known_account_can_refresh_but_search_cards_cannot_supply_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            dest=folder/'trends'/'discovery'
            dest.mkdir(parents=True)
            profile=dict(name='Paper',market='GB')
            save(folder/'product.json',dict(profile,topics=[dict(keyword='saved draft')]))
            save(folder/'trend-sources.json',dict(searchProfiles=[dict(platform='tiktok',creator='studio')]))
            self.assertEqual(list(targets(folder,'tiktok',[],{('tiktok','studio')})),[('studio','selected profile')])
            save(dest/'profile-sample.json',dict(profile=profile,rows=[dict(self.row,provider='public search')]))
            with self.assertRaises(ValueError):
                run(folder)
            save(dest/'profile-sample.json',dict(profile=profile,rows=self.rows))
            save(folder/'search-results.json',[dict(self.row,caption='#ad',placement='paid')])
            self.assertEqual(run(folder)['breakouts'],0)

    def test_discovery_gates_before_preferences_and_keeps_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            dest=folder/'trends'/'discovery'/'reviews'/'work'
            dest.mkdir(parents=True)
            profile=dict(name='Paper',market='GB')
            save(folder/'product.json',dict(profile,topics=[dict(keyword='saved draft')]))
            save(dest/'profile-sample.json',dict(profile=profile,rows=self.rows))
            result=run(folder,scope='work')
            self.assertEqual(result['breakouts'],1)
            self.assertEqual(read(Path(result['shortlist']))['shortlist'][0]['url'],self.row['url'])
            self.assertEqual(run(folder,scope='work',queries=['unrelated'])['breakouts'],0)
            run(folder,scope='work')
            run(folder,scope='work',review='tiktok:'+self.rows[1]['id'],decision='yes',reason='Liked the story')
            self.assertEqual(len(read(dest/'report.json')['performance']['shortlist']),1)
            self.assertEqual(run(folder)['breakouts'],0)
            save(folder/'trend-sources.json',dict(performance=dict(min_views=9000)))
            self.assertEqual(run(folder,scope='work')['breakouts'],0)
            save(dest/'profile-sample.json',dict(profile=dict(name='Other',market='GB'),rows=self.rows))
            with self.assertRaises(ValueError):
                run(folder,scope='work')
