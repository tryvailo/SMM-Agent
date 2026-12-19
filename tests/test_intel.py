import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ci.collect import post_url,read,write
from ci.report import build,candidates,parse_export
from ci.watch import collect,match

class Intelligence(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d=Path(d.name)
        self.p={'name':'Example','market':'US'}
        self.v={'brand':'A','url':'https://www.tiktok.com/@demo/video/123456789098765',
                'views':500,'measured':'2026-12-01T14:00:00+00:00','provider':'test','creator':'demo'}
    def test_urls(self):
        self.assertEqual(post_url('https://instagram.com/reel/ABCxyz_/?igsh=zzz')[1],'ABCxyz_')
        for url in ['file:///tmp/foo','https://www.tiktok.com.fake.org/@x/video/123456789098765','--config','https://example.com']:
            with self.assertRaises(ValueError):post_url(url)
    def test_mentions(self):
        self.assertFalse(match('generic office tip', ['ice']))
        self.assertTrue(match('Try @SUMMARY App.', ['summary app']))
    def test_history(self):
        write(self.d/'links.json',[self.v,self.v])
        for i in range(2):
            r=build(self.d,self.p)
            self.assertEqual(len(r['videos']),1)
            self.assertIsNone(r['videos'][0]['comments'])
        write(self.d/'links.json',[dict(self.v,measured='2026-12-02T14:00:00+00:00',views=800)])
        self.assertEqual(build(self.d,self.p)['videos'][0]['change'],300)
        db=sqlite3.connect(self.d/'history.sqlite')
        self.addCleanup(db.close)
        self.assertEqual(db.execute('select count(*) from snapshots').fetchone()[0],2)
    def test_unconfirmed(self):
        write(self.d/'profiles.json',{'demo':[dict(self.v,id='123456789098765',brand=None)]})
        r=build(self.d,self.p)
        self.assertEqual((len(r['videos']),len(r['review'])),(0,1))
    def test_catalog(self):
        a=dict(name='App',url='https://apps.apple.com/us/app/demo/id1',domain='https://demo.com',id=1,term='memo',entity='software',position=4)
        rows=candidates(self.p,{'US|software|memo':{'items':[a]},'FR|software|memo':{'items':[dict(a,id=2,domain='https://other.com')]}},{'se':'g_us','results':[{'url':'https://www.demo.com/','query':'memo','position':1}]})
        self.assertEqual((len(rows),rows[0]['hits']),(1,2))
    def test_openoutlier(self):
        f=self.d/'export.csv'
        f.write_text('\ufeffrank,url,shortcode,type,views,likes,comments,shares,caption\n1,https://www.instagram.com/reel/Test_123/,Test_123,reel,22100,140,0,,"a,b"\n')
        r=parse_export(f,'Brand','creator','2026-12-15T13:00:00Z')[0]
        self.assertEqual((r['platform'],r['views'],r['comments'],r['shares']),('reels',22100,0,None))
        self.assertNotIn('caption',r)
        f.write_text("platform,url,account,views,saves\ntiktok,"+self.v['url']+",'@demo,100,5\n")
        self.assertEqual(parse_export(f,'Brand','demo','2026-12-15T13:00:00Z')[0]['saves'],5)
        with self.assertRaises(ValueError):parse_export(f,'Brand','other','2026-12-15T13:00:00Z')
    def test_report_escape(self):
        write(self.d/'links.json',[dict(self.v,brand='</script><script>alert(1)</script>')])
        build(self.d,self.p)
        self.assertNotIn('<script>alert(1)',(self.d/'report.html').read_text())
    def test_profile_failure(self):
        write(self.d/'profiles.json',{'a':[self.v]})
        with patch('ci.watch.feed',side_effect=OSError),patch('ci.watch.time.sleep'):
            collect(self.d,{'watch':[{'creator':'a','brand':'A'}]})
        self.assertEqual(read(self.d/'profiles.json')['a'],[self.v])
        self.assertEqual(read(self.d/'watch-status.json')['errors'],['a'])
