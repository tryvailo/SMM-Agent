import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ci.collect import write
from ops import monitor,orders,schedule
from ops.__main__ import collect_rows


class Metrics(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        write(self.root/'product.json',dict(name='Demo',market='FR'))
        self.cut=dict(digest='0'*64,variant='intro-A')
        orders.schema(self.db)
        orders.campaigns(self.db,[self.cut],['channel'])
        self.code=self.results()['campaigns'][0]['code']
        self.start='2025-01-01T00:00:00Z'
        self.row=dict(creator='creator',url='https://www.instagram.com/reel/ABCDE/',
                      measured=self.start,brand='Sample',views=120)

    def results(self):
        return orders.reconcile(self.db,{})

    def pay(self,num,code=None,at=None):
        orders.event(self.db,'e'+num,'paid',at or self.start,self.code if code is None else code,'o'+num,'100','USD')

    def test_identity_and_channels(self):
        orders.campaigns(self.db,[self.cut],['channel','other'])
        orders.campaigns(self.db,[self.cut],['channel'],'second')
        data=self.results()['campaigns']
        self.assertEqual(len(set(x['code'] for x in data)),3)
        self.assertEqual(data[0]['code'],self.code)
        self.assertEqual(orders.link({},self.code),'')
        self.assertEqual(orders.link({'destination':'https://example.org/?campaign=x&v=1'},self.code),
                         'https://example.org/?v=1&campaign='+self.code)

    def test_campaign_placements_distinguish_identical_video(self):
        channels=['tiktok','instagram']
        first=dict(self.cut,run='campaign-'+'a'*20,campaign=dict(channel='tiktok'))
        second=dict(first,run='campaign-'+'b'*20)
        default,=orders.campaigns(self.db,[self.cut],['tiktok'])
        a,b=orders.campaigns(self.db,[first,second],channels)
        self.assertEqual(len({default,a,b}),3)
        self.assertEqual(orders.campaigns(self.db,[first],channels),[a])
        self.assertEqual(orders.campaigns(self.db,[first],['instagram']),[])
        with self.assertRaisesRegex(ValueError,'receipt'):
            orders.campaigns(self.db,[dict(first,title='Changed')],channels)

    def test_publish_late_and_exact_window(self):
        self.pay('a')
        self.assertEqual(self.results()['unassigned'],{'unpublished':1})
        orders.record(self.db,self.code,'id',self.start,500)
        self.pay('b',at='2025-01-30T23:59:59Z')
        self.pay('c',at='2025-01-31T02:00:00+02:00')
        self.pay('d',at='2024-12-31T23:59:59Z')
        self.pay('e','')
        self.pay('f','OTHER')
        self.assertEqual(self.results()['attributed'],2)
        self.assertEqual(self.results()['campaigns'][0]['per1000'],4)
        self.assertEqual(self.results()['unassigned'],dict(late=1,before=1,missing=1,unknown=1))
        with self.assertRaises(ValueError):orders.record(self.db,self.code,'changed',self.start)

    def test_returns_and_replay(self):
        orders.record(self.db,self.code,'p',self.start,'0')
        orders.event(self.db,'r','refund',self.start,'','o1','80','USD')
        self.assertEqual(self.results()['pending_refunds'],1)
        self.pay('1')
        self.pay('1')
        orders.validate_orders(self.db)
        self.assertEqual(self.results()['net'],{'USD':20})
        self.assertIsNone(self.results()['campaigns'][0]['per1000'])
        orders.event(self.db,'r2','refund',self.start,'','o1','20','USD')
        self.assertEqual(self.results()['attributed'],0)
        orders.event(self.db,'r3','refund',self.start,'','o1','1','USD')
        with self.assertRaises(ValueError):orders.validate_orders(self.db)

    def test_conflicting_import_atomic(self):
        p=self.root/'events.csv'
        first=f'event,paid,{self.start},{self.code},order,1000,GBP\n'
        for bad in [first.replace('event','different'),first.replace('1000','99'),first.replace('paid','pending')]:
            p.write_text(','.join(orders.FIELDS)+'\n'+first+bad)
            with self.assertRaises((ValueError,sqlite3.IntegrityError)):orders.load(self.db,p)
            self.assertEqual(self.results()['events'],0)

    def test_platform_block_and_partial_update(self):
        second=dict(self.row,url='https://www.instagram.com/reel/FGHIJ/')
        write(self.root/'links.json',[self.row,second])
        write(self.root/'discovery.json',{'watch':[dict(creator='demo',brand='Sample',official=True)]})
        monitor.scan(self.db,self.root)
        entry=dict(self.row,id='123456789123',url='https://www.tiktok.com/@demo/video/123456789123',views=0)
        with patch('ops.monitor.collect.refresh',side_effect=ValueError('login_or_rate_limit')) as request,\
             patch('ops.monitor.watch.feed',return_value=[entry]):
            state=monitor.scan(self.db,self.root,True,lambda _:None)
        request.assert_called_once()
        self.assertEqual(state['blocked'],['reels'])
        self.assertEqual(state['new'],['tiktok:123456789123'])
        self.assertEqual(len(monitor.snapshot(self.db)),3)
        self.assertFalse(monitor.scan(self.db,self.root)['new'])

    def test_observation_idempotency_and_delta(self):
        monitor.schema(self.db)
        monitor.ingest(self.db,self.row)
        monitor.ingest(self.db,self.row)
        self.assertNotIn('delta_views',monitor.snapshot(self.db)[0])
        p=self.root/'observations.csv'
        p.write_text('brand,creator,url,measured,views,likes,comments,shares,saves\n'
                     f"Sample,creator,{self.row['url']},2025-01-02,173,,,,\n")
        collect_rows(self.db,p)
        self.assertEqual(monitor.snapshot(self.db)[0]['delta_views'],53)
        self.assertEqual(self.db.execute('SELECT count(*) FROM readings').fetchone()[0],2)

    def test_schedule_is_local_and_scoped(self):
        cfg=schedule.config(self.root,'08:15',False)
        second=schedule.config(self.root/'sub','08:15',True)
        self.assertNotEqual(cfg['Label'],second['Label'])
        self.assertNotIn('--public',cfg['ProgramArguments'])
        self.assertIn('--public',second['ProgramArguments'])
        self.assertEqual(cfg['StartCalendarInterval'],dict(Hour=8,Minute=15))
        with self.assertRaises(ValueError):schedule.config(self.root,'25:01',False)

