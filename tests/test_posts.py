"""Synthetic dates, excerpts and IDs. No platform access."""
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from posts.__main__ import run
from posts.copy import check_voice, compose
from posts.research import identity
from trends.storage import read, save


TODAY = date(2026, 4, 12)


def row(channel='x', n=1, age=1, term='design review', **updates):
    url = (f'https://x.com/user{n}/status/{n}?s=42' if channel == 'x'
           else f'https://www.linkedin.com/posts/user{n}_abc-activity-{n}-AbCd?utm_source=app')
    data = dict(channel=channel, author=f'user{n}', url=url, placement='organic',
                published=(TODAY - timedelta(days=age)).isoformat(), market='GB',
                language='en', excerpt=f'Example {n} about {term} and client feedback.')
    data.update(updates)
    return data


class Posts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.product = dict(name='Sample', market='GB', language='en', audience='Designers', goal='First proof',
                            cta='Try it.', topics=[dict(keyword='design review', pain='Which file?',
                                                        action='Check the label.', result='Version two won.')])
        save(self.root/'product.json', self.product)
        save(self.root/'trend-sources.json', {'topicTerms': {'design review': ['version history']}})
        initial = run(self.root, 'init', 'week', ['x=cofounder', 'linkedin=co-builder'])
        self.req = Path(initial['request'])
        self.batch = self.req.parent
        self.pool = Path(initial['observations'])
        self.request = read(self.req)
        self.x, self.li = self.request['posts']
        for post in (self.x, self.li):
            post.update(verified=True, proof='Local test card 1')
        self.rows = [row(), row(n=2, age=6), row(n=3, age=7),
                     row('linkedin', 1, 0, 'version history'), row('linkedin', 2, 2, 'version history')]

    def research(self):
        save(self.req, self.request)
        save(self.pool, self.rows)
        return run(self.root, 'research', 'week', today=TODAY)

    def build(self, day=TODAY):
        return run(self.root, 'build', 'week', today=day)

    def test_search_per_post_and_per_platform(self):
        self.assertEqual(self.x['keywords'], ['design review', 'version history'])
        self.rows.append(row('linkedin', 4, 1, 'version history', excerpt='<script>version history</script>'))
        result = self.research()
        self.assertEqual(result['status'], 'researched')
        x, li = read(Path(result['research']))['posts']
        self.assertEqual([x['keyword'], li['keyword']], ['design review', 'version history'])
        self.assertEqual(x['ranking'][0]['signal'], 'more_authors')
        self.assertEqual(x['ranking'][0]['previous'], 1)
        self.assertEqual(li['ranking'][0]['signal'], 'no_baseline')
        self.assertEqual(x['suggestions'][0], dict(phrase='client feedback', authors=2))
        self.assertIn('site:x.com', x['ranking'][0]['query'])
        self.assertIn('linkedin.com/search', li['ranking'][0]['search'])
        self.assertNotIn('?', x['sources'][0]['url'])
        self.assertIn('&lt;script&gt;', Path(result['preview']).read_text())
        self.assertIn('activity:1/', li['sources'][0]['url'])
        self.request['posts'].append(dict(self.x, id='extra', keywords=['invoice']))
        self.assertEqual(self.research()['held'], ['extra'])
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(list(self.batch.glob('review-*')))

    def test_never_substitute_promotion_duplicates_or_other_platforms(self):
        self.rows = [row(), row(n=2, age=14), row(n=3, age=-1), row(n=4, placement='paid'),
                     row(n=5, market='US'), row(n=6, language='ru'), row(n=7, placement='unknown'),
                     row(n=8, excerpt=row()['excerpt']), row(n=9, url='https://x.com/user9/status/1'),
                     row(n=10, author='@USER1', url='https://twitter.com/USER1/status/10'),
                     row(n=11, term='redesign reviews')]
        result = self.research()
        self.assertEqual(result['held'], ['x-1', 'linkedin-1'])
        data = read(Path(result['research']))
        self.assertEqual(data['excluded'], dict(future_or_old=2, other_market_or_language=2,
                                                paid_or_unconfirmed=2, duplicate_or_empty=2))
        self.assertEqual(data['posts'][0]['ranking'][0]['recent'], 1)
        self.assertEqual(data['posts'][1]['sources'], [])
        self.assertNotIn('copy_edits', result)

    def test_require_current_evidence_and_verified_claims(self):
        with self.assertRaises(ValueError):
            self.build()
        path = Path(self.research()['research'])
        with self.assertRaises(ValueError):
            self.build(TODAY+timedelta(days=1))
        data = read(path)
        data['posts'][0]['keyword'] = 'arbitrary'
        save(path, data)
        with self.assertRaises(ValueError):
            self.build()
        self.research()
        save(self.pool, self.rows[:-1])
        with self.assertRaises(ValueError):
            self.build()
        self.research()
        self.x['author'] = 'team'
        save(self.req, self.request)
        with self.assertRaises(ValueError):
            self.build()
        self.li['verified'] = False
        self.research()
        with self.assertRaisesRegex(ValueError, 'verified'):
            self.build()
        self.assertFalse(list(self.batch.glob('review-*')))

    def test_private_cards_copy_edits_and_new_snapshots(self):
        Image.new('RGB', (700, 350), 'red').save(self.root/'photo.jpg')
        self.li['image'] = dict(file='photo.jpg', cleared=True, alt='Red panel', credit='Own artwork')
        edits = Path(self.research()['copy_edits'])
        result = self.build()
        self.assertEqual(result['status'], 'private_review')
        drafts = read(Path(result['posts']))['drafts']
        self.assertIn('co-founded', drafts['x-1']['text'])
        self.assertIn('help build', drafts['linkedin-1']['text'])
        self.assertNotIn('found', drafts['linkedin-1']['text'])
        self.assertIn('Red panel', drafts['linkedin-1']['alt'])
        for key, size in [('x-1', (1600, 900)), ('linkedin-1', (1200, 1500))]:
            d = drafts[key]
            self.assertIn(d['keyword'], d['text'])
            self.assertNotIn('client feedback', d['text'])
            folder = Path(result['preview']).parent
            self.assertEqual((folder/(key+'.alt.txt')).read_text().strip(), d['alt'])
            with Image.open(folder/d['image']) as im:
                self.assertEqual(im.size, size)
                if key == 'linkedin-1':
                    self.assertGreater(im.getpixel((600, 1100))[0], 245)
        save(edits, {'x-1': 'An edited design review.', 'linkedin-1': ''})
        self.research()
        second = self.build()
        self.assertNotEqual(second['preview'], result['preview'])
        self.assertEqual(read(Path(second['posts']))['drafts']['x-1']['text'], 'An edited design review.')
        self.assertTrue(Path(result['preview']).is_file())
        self.assertFalse((self.root/'calendar').exists())

    def test_reject_unrelated_edits_role_leaks_and_oversized_copy(self):
        edits = Path(self.research()['copy_edits'])
        for bad in ['An unrelated sentence.', 'As a co‑founder, I use version history.', 'We founded version history.']:
            save(edits, {'x-1': '', 'linkedin-1': bad})
            with self.assertRaises(ValueError):
                self.build()
        with self.assertRaises(ValueError):
            check_voice('co-builder', 'Мы сооснователи')
        for text in ['a'*280, '🚲'*138]:
            with self.assertRaises(ValueError):
                compose(self.product, self.x, 'test', text + ' test')
        for author in ('founder', 'cofounder', 'co-builder', 'team', 'expert'):
            content = compose(dict(self.product, language='ru'), dict(self.x, author=author), 'выбор версии')
            self.assertIn('выбор версии', content['text'])

    def test_fail_closed_for_unsafe_inputs(self):
        for url in ['https://x.com.evil.org/test', 'https://user1@x.com/user1/status/1', 'javascript:alert(1)',
                    'https://x.com/other/status/1', 'https://linkedin.com/feed/update/urn:li:activity:1']:
            with self.assertRaises(ValueError):
                identity(row(url=url))
        with self.assertRaises(FileExistsError):
            run(self.root, 'init', 'week', ['x=team'])
        for authors in ([], ['x=other'], ['x=team', 'x=expert'], ['tiktok=team']):
            with self.assertRaises(ValueError):
                run(self.root, 'init', 'bad', authors)
        (self.root/'link.png').symlink_to(self.req)
        for file, rights in [('/tmp/photo.png', True), ('../photo.png', True), ('link.png', True), ('art.png', False)]:
            self.x['image'] = dict(file=file, cleared=rights, credit='Team', alt='A card')
            self.research()
            with self.assertRaises(ValueError):
                self.build()
        (self.root/'posts'/'linked').symlink_to(self.batch)
        with self.assertRaises(ValueError):
            run(self.root, 'research', 'linked')
        with self.assertRaises(ValueError):
            run(self.root, 'init', '../escape', ['x=team'])

    def test_archive_only_profile_can_begin_with_blank_fields(self):
        self.product.pop('topics')
        save(self.root/'product.json', dict(self.product, editorialOnly=True))
        result = run(self.root, 'init', 'story', ['linkedin=expert'])
        self.assertEqual(read(Path(result['request']))['posts'][0]['topic'], '')
        with self.assertRaises(ValueError):
            run(self.root, 'research', 'story')
