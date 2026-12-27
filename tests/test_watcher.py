import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ops import watcher, watch_feed, watch_worker as w, watch_page, schedule
from trends.collect import collect, instant

T = 1700000000
H = 3600


def target(handle='creator',net='tiktok'):
    return dict(platform=net, creator=handle, brand='Brand', official=False, terms=['Brand'])


def item(i=0, views=80, caption='BRAND demo', published=T):
    pid=str(10000000000000+i)
    return dict(id=pid,url='https://www.tiktok.com/@creator/video/'+pid,views=views,
                caption=caption,published=w.stamp(published))


class WatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name).resolve()
        self.cfg=dict(product='Example',market='GB',known={},targets=[target()])
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)

    def scan(self,when,reader):
        return w.scan(self.db,self.cfg,clock=lambda:when,pause=lambda _:None,request=reader)

    def test_new_and_context_only_no_overpoll(self):
        first=self.scan(T,lambda *_:[item(),item(1,caption='rebranding')])
        self.assertEqual(first['measurements'],2)
        self.assertEqual(self.scan(T+60,lambda *_:self.fail())['requests'],0)
        second=self.scan(T+3*H,lambda *_:[item(2,published=T+2*H),item(views=140)])
        self.assertEqual(second['measurements'],2)
        self.assertEqual(len(w.latest(self.db)),3)
        watch_page.publish(self.folder,self.db,self.cfg,second,w.latest(self.db),w.checkpoint)
        data=json.loads((self.folder/'watch.json').read_text())
        self.assertEqual(data['status']['recent_linked'],2)
        self.assertEqual(next(r for r in data['rows'] if 'delta' in r)['hourly'],20)
        self.assertNotIn('BRAND demo',json.dumps(data))
        self.assertEqual(self.db.execute('SELECT count(*) FROM samples').fetchone()[0],4)

    def test_local_radar_replay_and_notification_opt_in(self):
        for i,views in enumerate((10,20,50)):
            status=self.scan(T+i*3*H,lambda *_:[item(views=views)])
        with patch.object(subprocess,'run') as notify:
            watch_page.publish(self.folder,self.db,self.cfg,status,w.latest(self.db),w.checkpoint)
            self.assertEqual(status['new_alerts'],1)
            self.assertEqual(status['accelerating'],1)
            notify.assert_not_called()
            self.cfg['notify']=True
            watch_page.publish(self.folder,self.db,self.cfg,status,w.latest(self.db),w.checkpoint)
            self.assertEqual(status['new_alerts'],0)
            notify.assert_not_called()
        self.assertIn('3.00×',(self.folder/'index.html').read_text())

    def test_notification_only_sends_a_count_and_failure_is_nonblocking(self):
        self.cfg['notify']=True
        for i,views in enumerate((10,20,50)):
            status=self.scan(T+i*3*H,lambda *_:[item(views=views)])
        with patch.object(watch_page.sys,'platform','darwin'), patch.object(
                subprocess,'run',side_effect=OSError('notification unavailable')) as request:
            watch_page.publish(self.folder,self.db,self.cfg,status,w.latest(self.db),w.checkpoint)
            self.assertEqual(status['notification'],'failed')
            self.assertTrue((self.folder/'index.html').exists())
            request.assert_called_once()
            payload=request.call_args.args[0][-1]
            self.assertIn('1 new growth',payload)
            self.assertNotIn('creator',payload)
            self.assertNotIn('Brand',payload)

    def test_checkpoint_priority_fallback_and_missed_window(self):
        self.scan(T+5*H,lambda *_:[item()])
        result=self.scan(T+6*H+1,lambda net,handle,link=None:[item(views=125)] if link else [item(1)])
        self.assertEqual(result['requests'],2)
        self.assertEqual(w.due_windows(self.db,T+6*H+2),{})
        self.assertEqual(w.due_windows(self.db,T+25*H),{})
        for h in [24,48,72]:
            self.assertTrue(w.due_windows(self.db,T+h*H))
            self.scan(T+h*H,lambda *_:[item(i,views=h*50) for i in range(2)])
        watch_page.publish(self.folder,self.db,self.cfg,dict(at=w.stamp(T+72*H)),w.latest(self.db),w.checkpoint)
        data=json.loads((self.folder/'watch.json').read_text())
        self.assertEqual(len(data['rows'][0]['windows']),4)
        self.assertIsNone(w.checkpoint('2023-11-14',T+6*H))

    def test_backoff_survives_ticks_and_keeps_previous_data(self):
        self.cfg['targets'].append(target('other','reels'))
        calls=[]
        def read(net,handle):
            calls.append(net)
            if net=='reels':
                raise watch_feed.FeedError('restricted')
            return [item()]
        self.scan(T,read)
        self.scan(T+4*H,read)
        self.assertEqual(calls,['reels','tiktok','tiktok'])
        self.assertEqual(self.scan(T+8*H,lambda *_:[])['measurements'],0)
        self.assertEqual(w.latest(self.db)[0]['views'],80)
        self.cfg['product']='Other'
        with self.assertRaises(ValueError):
            self.scan(T+24*H,read)

    def test_validation(self):
        self.assertEqual(self.scan(T,lambda *_:[item(views=None),item(views=-1),
            item(published=T+1),dict(item(),url='https://example.org')])['measurements'],0)
        self.assertEqual(w.latest(self.db),[])
        with self.assertRaises(ValueError):
            watch_feed.fetch('tiktok','../other')

    def test_tiktok_public_flags_and_mapping(self):
        with patch.object(watch_feed,'command',return_value=json.dumps(dict(id=item()['id'],views=0,stamp=T))) as call:
            row=watch_feed.fetch('tiktok','creator')[0]
        self.assertEqual(row['published'],w.stamp(T))
        self.assertEqual(row['views'],0)
        argv=call.call_args.args[0]
        for flag in ['--skip-download','--ignore-config','--no-remote-components','--no-plugin-dirs']:
            self.assertIn(flag,argv)
        self.assertEqual(argv[-1],'https://www.tiktok.com/@creator')
        self.assertNotIn('--cookies',argv)

    def test_instagram_only_explicit_counts_for_the_owner(self):
        r=dict(code='abcde',user={'username':'creator'},product_type='clips',play_count=234,taken_at=T)
        data=[r,dict(r,code='wrong',user={'username':'other'}),dict(r,code='hidden',play_count=None)]
        html='<script type="application/json">'+json.dumps(data)+'</script>\n200'
        with patch.object(watch_feed,'command',return_value=html):
            self.assertEqual([x['id'] for x in watch_feed.fetch('reels','creator')],['abcde'])
        for body,reason in [('<title>Log in</title>\n200','restricted'),('empty\n200','no_public_counts')]:
            with patch.object(watch_feed,'command',return_value=body):
                with self.assertRaisesRegex(watch_feed.FeedError,reason):
                    watch_feed.fetch('reels','creator')

    def test_public_permission_required_and_private_worker(self):
        p=self.folder/'product'
        p.mkdir()
        (p/'product.json').write_text(json.dumps(dict(name='Demo',market='GB',internal='never-copy')))
        (p/'trend-sources.json').write_text(json.dumps(dict(accounts=[target()])))
        r=subprocess.run(['python3','-B','-m','ops.watcher',str(p),'schedule'],capture_output=True)
        self.assertNotEqual(r.returncode,0)
        with patch.object(schedule,'home',return_value=self.folder/'work'),patch('shutil.which',return_value='/bin/example'):
            root=schedule.watch_home(p)
            watcher.sync(p,root)
            self.assertNotIn('never-copy',(root/'config.json').read_text())
            self.assertFalse((root/'ops/studio.py').exists())
            db=sqlite3.connect(root/'watch.sqlite')
            self.addCleanup(db.close)
            w.scan(db,watcher.settings(p),clock=lambda:T,pause=lambda _:None,request=lambda *_:[item()])
            posts,stats=collect(p,None,instant(w.stamp(T+1)))
            self.assertEqual(stats['watcher_rows'],1)
            self.assertEqual(posts[0]['brand'],'Brand')
            self.assertFalse(schedule.watch_home(self.folder/'other').exists())

    def test_schedule_does_not_replace_daily(self):
        with patch.object(watcher.sys,'platform','darwin'),patch.object(Path,'home',return_value=self.folder),patch.object(subprocess,'run') as ctl:
            ctl.return_value.returncode=0
            ctl.side_effect=[subprocess.CompletedProcess([],1),subprocess.CompletedProcess([],0),
                             subprocess.CompletedProcess([],0)]
            root=schedule.watch_home(self.folder/'product')
            status=watcher.timer(root,'schedule')
            self.assertTrue(status['active'])
            self.assertNotIn('.daily.',status['label'])
            spec=watcher.plistlib.loads(next((self.folder/'Library/LaunchAgents').glob('*.plist')).read_bytes())
            self.assertEqual(spec['StartInterval'],1800)
            self.assertEqual(spec['ProgramArguments'][-1],'ops.watch_worker')
