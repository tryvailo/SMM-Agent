import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json

import numpy as np
from frames import measure, W, H
from build import stamp,compile_kit
from run import shortlist


class ProductionTests(unittest.TestCase):
    def test_delta(self):
        frames=np.zeros((8,H,W,3),dtype=np.uint8)
        self.assertEqual(measure(frames)['change_seconds'],[])
        frames[4:]=255
        self.assertEqual(measure(frames)['change_seconds'],[1.0])

    def test_stamp(self):
        self.assertEqual(stamp(62.25),'00:01:02,250')

    def test_kit(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'production').mkdir()
            def save(file,obj):
                (p/file).write_text(json.dumps(obj))
            save('product.json',dict(name='Test',market='US',language='en',audience='demo',restrictions='',goal='sales',cta='Try it.'))
            row=dict(id='M',brand='X',creator='y',views=30,url='https://example.org',source='https://example.org',measured='2026-12-17')
            save('production/ranking.json',dict(ranking=dict(tiktok=[row],instagram=[])))
            save('visuals.json',dict(M=['</script>','shot','test']))
            save('direction.json',[dict(name='a',slug='a',channel='TikTok',keyword='a',why='a',props='a',
                hooks=['One','Two'],refs=['M'],scenes=[[2,'','','hook','VO'],[4,'','','demo','CLIP'],[7,'','','cta','VO']])])
            self.assertTrue(shortlist(p,1)[0]['reviewed'])
            m=compile_kit(p)
            a,b=m['items'][0]['variants']
            self.assertEqual(a['blocks'][1:],b['blocks'][1:])
            with ZipFile(p/'production/kit.zip') as z:
                self.assertNotIn(b'demo',z.read('a-A.txt'))
                self.assertIn(b'demo',z.read('a-A.srt'))
                self.assertNotIn(b'"</script>"',z.read('index.html'))
            save('visuals.json',{})
            with self.assertRaises(KeyError):
                compile_kit(p)

