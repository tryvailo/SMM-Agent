import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from trends.discovery import classify, matches, public_scan, run, validate, read, save, targets
from trends.keyword_pages import Results, FeedError, search, search_url


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p=Path(folder.name).resolve()
        self.root=self.p/'trends'/'discovery'
        self.now=datetime.now(timezone.utc)
        self.identity={'name':'Project','market':'GB'}
        save(self.p/'product.json',dict(self.identity,topics=[dict(keyword='file revisions')]))
        save(self.p/'trend-sources.json',dict(topicTerms={'file revisions':['version history']},relatedTerms=['backup']))

    def rows(self):
        for i in range(13):
            yield dict(url=f'https://www.tiktok.com/@studio/video/{400000000000+i}',
                       platform='tiktok',creator='studio',views=6123 if i==0 else 980,
                       published=(self.now-timedelta(days=i+4)).isoformat(),
                       measured=self.now.isoformat(),provider='public profile',
                       caption='#VersionHistory <script>x</script>' if not i else 'other')

    def snapshot(self,rows):
        self.root.mkdir(parents=True,exist_ok=True)
        save(self.root/'snapshot.json',dict(profile=self.identity,rows=rows,checks=[],paused={}))

    def test_matches(self):
        self.assertEqual(matches('A #FileRevisions and #Точные_Даты',['file revisions','точные даты','filed']),['file revisions','точные даты'])
        self.assertEqual(classify('backup',[],['backup'])[0],'adjacent')
        self.assertFalse(matches('fireflies',['fire']))
        self.assertFalse(matches('backup @backup',['#backup']))
        self.assertEqual(matches('#BackUp',['#backup']),['#backup'])
        run(self.p,['case test','Case Test'])
        self.assertEqual(read(self.root/'report.json')['terms'],['case test'])
        self.assertTrue(search_url('reels','a #b').endswith('a%20%23b'))

    def test_profiles_score_once_without_admitting_brands(self):
        rows=list(self.rows())
        self.snapshot(rows)
        save(self.p/'search-results.json',[dict(rows[0],brand='Claim')])
        result=run(self.p)
        self.assertEqual((result['week'],result['topic_outliers'],result['additional_authors']),(1,1,1))
        hit=read(self.root/'report.json')['hits'][0]
        self.assertEqual(len(hit['baseline_ids']),12)
        self.assertAlmostEqual(hit['score']['ratio'],6.25,places=2)
        self.assertIsNone(hit['brand'])
        self.assertNotIn('<script>',Path(result['report']).read_text())
        self.assertFalse((self.p/'trends'/'report.json').exists())
        self.assertFalse((self.p/'discovery.json').exists())
        self.assertEqual(run(self.p,channel='reels')['matches'],0)
        self.assertEqual(run(self.p,['other'])['matches'],12)
        save(self.p/'product.json',dict(self.identity,name='Other',topics=[]))
        with self.assertRaises(ValueError):
            run(self.p,['other'])

    def test_search_selection_cannot_supply_history_or_launder_ads(self):
        rows=list(self.rows())
        save(self.p/'search-results.json',rows)
        self.assertEqual(run(self.p)['topic_outliers'],0)
        self.snapshot(rows)
        save(self.p/'search-results.json',[dict(rows[1],caption='#ad')])
        self.assertEqual(run(self.p)['topic_outliers'],0)
        save(self.p/'search-results.json',[dict(rows[0],caption='paid partnership')])
        run(self.p)
        self.assertEqual(read(self.root/'report.json')['hits'][0]['reason'],'paid')

    def test_identity_and_measurements(self):
        for change in [dict(creator='other'),dict(views=-1),dict(measured=None),dict(platform='reels'),
                       dict(url='https://evil.invalid/reel/XXXXX/'),dict(measured='2099-01-01')]:
            with self.assertRaises(ValueError):
                validate(dict(next(self.rows()),**change),self.now)

    def test_local_html_without_trusted_measurement(self):
        (self.p/'search-reels.html').write_text('''<a href="/owner/reel/ABCde/"><img alt="#FileRevisions"></a>
        <a href="https://evil.invalid/reel/11111/">on Instagram by user #FileRevisions</a>
        <script type="application/json">{"owner":{"username":"owner"},"code":"ABCde",
        "product_type":"clips","play_count":123,"caption":{"text":"#FileRevisions"}}</script>''')
        (self.p/'search-tiktok.html').write_text('<a href="/@maker/video/123456789012?x=1">Version history</a>')
        self.assertEqual(run(self.p)['matches'],2)
        for row in read(self.root/'report.json')['hits']:
            self.assertIsNone(row['views'])
            self.assertEqual(row['period'],'undated')
        page=Results('tiktok')
        page.feed('''<script type="application/json">[{"author":{"uniqueId":"maker"},"video":{},
        "id":"123456789012","stats":{"playCount":123},"desc":"#FileRevisions"}]</script>''')
        self.assertEqual(page.extract()[0]['views'],123)

    def test_restricted_stops_only_its_platform(self):
        with patch('trends.keyword_pages.command',return_value='<title>Login</title>\n200'):
            with self.assertRaises(FeedError):
                search('reels','example')
        def find(net,q):
            if net=='reels':
                raise FeedError('restricted')
            return []
        def request(net,handle):
            self.assertEqual((net,handle),('tiktok','studio'))
            raise FeedError('restricted')
        save(self.p/'product.json',dict(self.identity,competitors=['Studio','More']))
        rows,checks=public_scan(self.p,['reels','tiktok'],['test'],set(),2,{},find,request,lambda _:None)
        self.assertEqual([c['state'] for c in checks],['restricted','no_public_cards','restricted'])
        with patch('trends.discovery.public_scan',return_value=(rows,checks)):
            run(self.p,['test'],public=True)
        with patch('trends.discovery.targets',side_effect=AssertionError):
            run(self.p,['test'],public=True)
        self.assertEqual(read(self.root/'report.json')['checks'],checks)

    def test_keyword_hints_filtered_by_product_and_account(self):
        save(self.p/'intel.json',dict(self.identity,discovered=[
            dict(domain='studio.example',name='File revisions'),dict(domain='other.example',name='Other')]))
        self.assertEqual(list(targets(self.p,'reels',['file revisions'],set())),[('studio.example','publisher name hint')])
        self.assertEqual(list(targets(self.p,'reels',['file revisions'],{('reels','studio.example')})),[])

    def test_public_keyword_cards_expand_the_right_profile(self):
        calls=[]
        def find(net,term):
            self.assertEqual(net,'reels')
            return [dict(platform=net,id='first',creator='owner',url='https://www.instagram.com/reel/first/',
                         caption='#FileRevisions')]
        def request(net,handle):
            calls.append((net,handle))
            return [dict(id='other',url='https://www.instagram.com/reel/other/',views=53,
                         caption='Version history',published='2025-01-01')]
        rows,checks=public_scan(self.p,['reels'],['file revisions'],set(),1,{},find,request,lambda _:None)
        self.assertEqual(calls,[('reels','owner')])
        self.assertEqual([c['state'] for c in checks],['ok','ok'])
        with patch('trends.discovery.public_scan',return_value=(rows,checks)):
            run(self.p,public=True)
            run(self.p,public=True)
        self.assertEqual(len(read(self.root/'snapshot.json')['rows']),2)
        self.assertEqual(run(self.p)['additional'],2)
