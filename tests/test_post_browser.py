"""Browser intake uses synthetic cards. No account or network is needed."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from posts.__main__ import run as posts
from posts.browser import published_day, run
from posts.native import gate, safe_view
from posts.research import identity
from trends.storage import read, save, UTC


NOW = datetime(2026, 8, 19, 13, 30, tzinfo=UTC)


def card(channel, n, when='25m', **overrides):
    link = (f'https://x.com/studio{n}/status/{n}?s=21' if channel == 'x' else
            f'https://www.linkedin.com/posts/model-share-{n}-AbCd/?utm_source=tracking')
    row = dict(author=f'studio{n}', url=link, when=when, excerpt=f'Design review of client files {n}', marked=False)
    row.update(overrides)
    return row


class PostBrowser(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.profile = dict(name='Private name', market='GB', language='en', audience='Private audience',
                            goal='Private goal', topics=[dict(keyword='design review', pain='Which copy?',
                                                            action='Choose a file.', result='One version.')])
        save(self.root/'product.json', self.profile)
        init = posts(self.root, 'init', 'batch', ['x=team', 'linkedin=expert'])
        self.request = Path(init['request'])
        self.observations = Path(init['observations'])
        self.plan = self.go('plan')
        self.path = Path(self.plan['capture'])
        self.raw = dict(plan_id=self.plan['plan_id'], results=[
            dict(id=q['id'], status='read', observed_at=NOW.isoformat(),
                 cards=[card(q['channel'], n) for n in (1, 2)]) for q in self.plan['queries']])

    def go(self, mode, now=NOW):
        return run(self.root, 'batch', mode, now=now)

    def capture(self):
        save(self.path, self.raw)
        return self.go('capture')

    def test_queries_share_terms_only_and_never_contact_other_platforms(self):
        with patch('posts.native.scan', side_effect=AssertionError):
            self.assertNotIn('Private', json.dumps(self.plan))
            x, li = self.plan['queries']
            self.assertIn('since%3A2026-08-06', x['url'])
            self.assertIn('until%3A2026-08-20', x['url'])
            self.assertIn('lang%3Aen', x['url'])
            self.assertIn('date_posted', li['url'])
            request = read(self.request)
            request['posts'] = [request['posts'][0], dict(request['posts'][0], id='other')]
            save(self.request, request)
            self.assertEqual(len(self.go('plan')['queries']), 1)
            request['posts'][0]['keywords'] = ['https://invalid.example/']
            save(self.request, request)
            with self.assertRaises(ValueError):
                self.go('plan')

    def test_live_driver_handoff_and_rolling_sample(self):
        with patch('posts.native.scan', return_value=self.raw) as scan:
            result = self.go('public')
            scan.assert_called_once()
        self.assertEqual(result['hits'], 4)
        self.assertEqual(result['research']['status'], 'needs_research')
        self.assertEqual(read(self.observations), [])
        self.assertEqual(self.capture()['review'], result['review'])
        report = read(Path(result['report']))
        self.assertEqual(len(report['candidates']), 4)
        self.assertTrue(all('?' not in r['url'] for r in report['candidates']))
        self.assertEqual(report['posts'][0]['ranking'][0]['signal'], 'no_baseline')
        self.assertNotIn('placement', report['candidates'][0])
        tomorrow = NOW+timedelta(days=7)
        self.raw['plan_id'] = self.go('plan', tomorrow)['plan_id']
        for r in self.raw['results']:
            r.update(observed_at=tomorrow.isoformat(), cards=[card(r['id'].split('-')[0], i) for i in (3, 4, 5)])
        save(self.path, self.raw)
        new = self.go('capture', tomorrow)
        rank = read(Path(new['report']))['posts'][1]['ranking'][0]
        self.assertEqual((rank['recent'], rank['previous'], rank['signal']), (3, 2, 'more_authors'))
        self.assertEqual(new['research']['status'], 'needs_research')

    def test_screens_wrong_domain_ad_repost_date_and_unrelated(self):
        self.raw['results'][0]['cards'] += [
            card('x', 3, marked=True), card('x', 4, marked=None), card('x', 5, when='2025-01-01'),
            card('x', 6, when='13h'), card('x', 7, when='2026-08-19T17:00:00Z'),
            card('x', 8, url='https://x.com.invalid/studio8/status/8'),
            card('x', 9, excerpt='Unrelated'), card('x', 10, excerpt=card('x', 1)['excerpt']),
            card('x', 1), card('linkedin', 11), card('x', 12, excerpt='Design review <script>bad()</script>')]
        self.raw['results'][1].update(status='limited', cards=[])
        result = self.capture()
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['excluded'], dict(ad_repost_or_unknown=2, uncertain_or_outside_dates=3,
                                                  invalid_card=2, unrelated=1, duplicate=2))
        self.assertEqual(result['hits'], 3)
        report = read(Path(result['report']))
        self.assertEqual(len(report['candidates']), 3)
        self.assertEqual(report['posts'][1]['sources'], [])
        preview = Path(result['preview']).read_text()
        self.assertIn('&lt;script&gt;', preview)
        self.assertNotIn('<script>', preview)
        self.assertIn('limited', preview)

    def test_explicit_review_is_bound_and_idempotent(self):
        result = self.capture()
        path = Path(result['review'])
        review = read(path)
        review['accept'] = [dict(url=r['url'], original=True, placement='organic', market='GB',
                                 language='en', basis='Reviewed test fixture') for r in read(Path(result['report']))['candidates']]
        for key, value in [('market', 'US'), ('language', 'ru'), ('original', False), ('placement', 'paid'), ('basis', '')]:
            save(path, dict(review, accept=[review['accept'][0], dict(review['accept'][1], **{key:value})]))
            with self.assertRaises(ValueError):
                self.go('review')
            self.assertEqual(read(self.observations), [])
        save(path, review)
        added = self.go('review')
        self.assertEqual(added['added'], 4)
        self.assertEqual(added['research']['status'], 'researched')
        self.assertEqual(self.go('review')['added'], 0)
        with self.assertRaises(ValueError):
            self.go('review', NOW+timedelta(days=1))

    def test_reject_replay_swaps_missing_results_and_changed_brief(self):
        self.capture()
        with self.assertRaises(ValueError):
            self.go('capture', NOW+timedelta(days=1))
        self.raw['results'].reverse()
        with self.assertRaises(ValueError):
            self.capture()
        self.raw['results'].pop()
        with self.assertRaises(ValueError):
            self.capture()
        save(self.request, dict(read(self.request), accent='#ab4534'))
        with self.assertRaises(ValueError):
            self.capture()
        self.path.unlink()
        self.path.symlink_to(self.request)
        with self.assertRaises(ValueError):
            self.go('capture')

    def test_distinguishes_empty_and_access_failures(self):
        for state in ('no_results', 'login_required', 'blocked', 'limited', 'unrecognized', 'failed'):
            for r in self.raw['results']:
                r.update(status=state, cards=[])
            result = self.capture()
            self.assertEqual(result['hits'], 0)
            self.assertEqual(result['status'], 'no_matches' if state == 'no_results' else 'access_or_layout_issue')
        self.assertEqual(gate('https://x.com/i/flow/login', ''), 'login_required')
        self.assertEqual(gate('https://www.linkedin.com/checkpoint/', ''), 'blocked')
        self.assertEqual(gate('https://x.com/search', 'Rate limit'), 'limited')
        self.assertEqual(gate('https://x.com/search', 'No results for example'), 'no_results')

    def test_native_permalinks_and_uncertain_relative_dates(self):
        self.assertEqual(published_day('2h', NOW), NOW.date())
        self.assertIsNone(published_day('1d', NOW))
        self.assertIsNone(published_day('30m', NOW.replace(hour=0)))
        self.assertEqual(published_day('2026-08-16T23:35:00-03:00', NOW), date(2026,8,17))
        for kind in ('share', 'ugcPost'):
            link = f'https://www.linkedin.com/posts/case-{kind}-123-other/'
            row = dict(channel='linkedin', url=link+'?tracking=abc', author='slug')
            self.assertEqual(identity(row)[1], link)
            self.assertTrue(safe_view(link))
        self.assertTrue(safe_view('https://www.linkedin.com/safety/go/?url=https%3A%2F%2Flnkd.in%2Fp%2Fab_12'))
        self.assertFalse(safe_view('https://www.linkedin.com/safety/go/?url=https://evil.invalid'))
        self.assertFalse(safe_view('https://www.linkedin.com.evil.invalid/posts/a'))
