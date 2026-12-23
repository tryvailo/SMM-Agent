import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from ops import feedback, orders
from ci.collect import write

NOW=datetime(2026,1,1,12,tzinfo=timezone.utc)


def data():
    items=[]
    for n in range(7):
        day='2026-01-%02d'%(5+n)
        slug='idea'+str(n)
        items.append(dict(slug=slug,date=day,refs=['vid'+str(n)],keyword=slug,name='Story '+str(n),
                          hooks=['Opening one','Opening two'],variants=[dict(id=slug+'-A')],
                          slots=[dict(platform=p,local=day+'T15:00') for p in ('tiktok','instagram')]))
    return dict(name='Product',week=items[0]['date'],zone='UTC',items=items)


def signal(**patches):
    v=dict(id='vid1',brand='Another',url='https://example.org/a',platform='tiktok',views=300,
           delta_views=120,comparable=True,placement='unknown',
           previous=(NOW-timedelta(hours=32)).isoformat(),measured=(NOW-timedelta(hours=8)).isoformat())
    return {**v,**patches}


class Feedback(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name).resolve()
        self.w=data()
        self.profile=dict(name='Product',market='GB')
        self.f=self.p/'metrics'
        self.f.mkdir()
        self.db=sqlite3.connect(self.f/'metrics.sqlite')
        self.addCleanup(self.db.close)
        orders.schema(self.db)
        self.src=self.p/'production/weeks/2026-01-05.json'
        self.src.parent.mkdir(parents=True)
        write(self.src,self.w)

    def update(self,videos=None,config=None,issues=(),now=NOW):
        r=orders.reconcile(self.db,{})
        r.update(videos=[signal()] if videos is None else videos,issues=issues)
        self.latest=feedback.update(self.db,self.p,self.f,self.profile,r,config or {},now)
        return self.latest['weeks'][self.w['week']]

    def test_safe_experiment_and_no_churn(self):
        orig=self.src.read_bytes()
        plan=self.update()
        self.assertEqual(plan['rows'][0]['slug'],'idea1')
        self.assertEqual(plan['rows'][0]['kind'],'experiment')
        self.assertEqual(plan['rows'][0]['slots']['tiktok'],'2026-01-05T15:00')
        self.assertEqual(self.src.read_bytes(),orig)
        self.assertEqual(self.update()['revision'],plan['revision'])
        self.assertEqual(self.update([])['revision'],plan['revision'])
        self.assertEqual(len(self.latest['history']),1)

    def test_ignore_weak_ambiguous_and_incomparable(self):
        for patch_data in [dict(comparable=False),dict(placement='paid'),dict(previous_placement='paid'),
                           dict(delta_views=4),dict(measured='2025-12-01'),dict(delta_views=None),
                           dict(previous=(NOW-timedelta(hours=10)).isoformat()),
                           dict(previous=(NOW-timedelta(hours=110)).isoformat(),
                                measured=(NOW-timedelta(hours=60)).isoformat())]:
            self.assertFalse(feedback.trends([signal(**patch_data)],NOW))
        self.assertFalse(feedback.trends([signal(),signal(platform='reels')],NOW))

    def test_pin_near_deadline_and_failed_import(self):
        for plan in [self.update(issues=['events']),self.update(config={'feedback':{'pin':['idea1']}}),
                     self.update(now=NOW+timedelta(days=4)),self.update(config={'feedback':{'enabled':False}})]:
            self.assertEqual(plan['rows'][0]['slug'],'idea0')
        self.w['items'][0]['slots'][1]['local']='2026-01-05T16:00'
        write(self.src,self.w)
        self.assertEqual(self.update()['rows'][0]['slug'],'idea0')

    def purchases(self):
        orders.campaigns(self.db,[dict(variant='old-A',digest='1'*64)],['tiktok'])
        orders.campaigns(self.db,[dict(variant='old-A',digest='1'*64)],['tiktok'],'again')
        for i,row in enumerate(orders.reconcile(self.db,{})['campaigns']):
            orders.record(self.db,row['code'],'post'+str(i),'2025-11-01T00:00:00Z',600)
            for j in range(2):
                k=str(i*2+j)
                orders.event(self.db,'paid'+k,'paid','2025-11-02T00:00:00Z',row['code'],'order'+k,'100','USD')
        self.db.commit()
        return dict(feedback=dict(groups={'idea3':'family','old':'family'}))

    def test_sales_override_views_and_return_recalculates(self):
        self.update()
        settings=self.purchases()
        result=self.update(config=settings)
        moved=result['rows'][2]
        self.assertEqual((moved['slug'],moved['kind']),('idea3','sales'))
        self.assertEqual(moved['basis']['sales']['tiktok']['rate'],3.3333)
        self.assertEqual(result['revision'],2)
        for j in range(4):
            orders.event(self.db,'return'+str(j),'refund','2025-12-02T00:00:00Z','','order'+str(j),'100','USD')
        self.assertEqual(self.update(config=settings)['rows'][0]['slug'],'idea1')
        self.assertEqual(len(self.latest['history']),3)

    def test_background_and_render_lock(self):
        plan=self.update()
        temp=self.p/'temp'
        temp.mkdir()
        feedback.publish_cut(self.p,self.w['week'],'idea1-A',temp,self.p/'finished')
        self.src.unlink()
        with patch('ops.feedback.schedule.embedded',return_value=True):
            updated=self.update(config=self.purchases())
        self.assertEqual(updated['revision'],plan['revision'])
        self.assertEqual(updated['rows'][0]['locked'],'Закреплено')

    def test_sales_window_platforms_and_missing_measurements(self):
        self.purchases()
        a,b=orders.reconcile(self.db,{})['campaigns']
        for item in [dict(b,at=(NOW-timedelta(days=29)).isoformat()),dict(b,views7=None),
                     dict(b,platform='instagram'),dict(b,campaign={'name':'sale'}),dict(b,post=None),dict(b,post=a['post'])]:
            self.assertFalse(feedback.qualified([a,item],{},NOW))
        self.assertTrue(feedback.qualified([a,b],{},NOW))

    def test_change_of_source_plan_invalidates_order(self):
        plan=self.update()
        self.w['items'][0]['pinned']=True
        write(self.src,self.w)
        after=self.update()
        self.assertNotEqual(plan['digest'],after['digest'])
        self.assertEqual(after['rows'][0]['slug'],'idea0')


    def test_fully_refunded_alternative_no_longer_blocks_experiment(self):
        settings=self.purchases()
        settings['feedback']['groups']['idea0']='family'
        self.assertEqual(self.update(config=settings)['rows'][0]['slug'],'idea0')
        for j in range(4):
            orders.event(self.db,'refund'+str(j),'refund','2025-12-02T00:00:00Z','','order'+str(j),'100','USD')
        self.assertEqual(self.update(config=settings)['rows'][0]['slug'],'idea1')
