"""Growth radar. All observations are synthetic and all clocks are explicit."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trends.__main__ import run
from trends.alerts import growth, crossing
from trends.storage import read

NOW = datetime.now(timezone.utc).replace(microsecond=0)
H = timedelta(hours=1)


def post(counts, hours=None):
    hours = hours or list(range(-len(counts)+1, 1))
    return dict(start=NOW-6*H, end=NOW-6*H, imprecise=set(),
                samples={NOW+i*H:(value, 'fixture') for i,value in zip(hours, counts)})


class RadarTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.profile = dict(name='Demo',market='GB')
        self.write('product',self.profile)
        self.data = []
        self.notes = {}

    def write(self,name,data):
        (self.root/(name+'.json')).write_text(json.dumps(data))

    def add(self,creator,placement='unknown',counts=(10,20,50)):
        code = str(10000000000000+len(self.data))
        for i,n in enumerate(counts):
            self.data.append(dict(platform='tiktok',id=code,brand='Example',creator=creator,
                                  placement=placement,views=n,published=(NOW-6*H).isoformat(),
                                  measured=(NOW+(i-2)*H).isoformat(),
                                  url=f'https://www.tiktok.com/@{creator}/video/{code}'))
        self.notes[code] = dict(creator=creator,platform='tiktok',visual=True,scene='Start',
                                format='<script>Quiz</script>')
        self.write('hook-audit',dict(records=self.notes))
        self.write('intel',dict(self.profile,videos=self.data))
        return 'tiktok:'+code

    def radar(self,**kwargs):
        run(self.root, **kwargs)
        return read(self.root/'trends/report.json')['radar']

    def test_no_false_signal(self):
        for counts in [(1,3,7),(10,10,100),(20,10,100),(0,10,24)]:
            self.assertFalse((growth(post(counts),NOW) or {}).get('accelerating'))
        self.assertTrue(growth(post([0,10,25]),NOW)['accelerating'])
        # A rollback inside an interval cannot be hidden by the hourly sampling.
        self.assertIsNone(growth(post([10,20,15,60],[-2,-1,-.5,0]),NOW))
        self.assertIsNone(growth(post([1,2,20]),NOW+25*H))
        self.assertIsNone(growth(post([1,2,20]),NOW-H))

    def test_cooldown_and_rearm(self):
        state = {}
        def update(hour,up):
            return crossing(state, dict(times=[(NOW+hour*H).isoformat()],accelerating=up))
        self.assertTrue(update(0,True))
        self.assertFalse(update(0,True))
        self.assertFalse(update(1,False))
        self.assertFalse(update(2,True))
        self.assertFalse(update(1,False))
        self.assertFalse(update(25,True))
        self.assertFalse(update(26,False))
        self.assertTrue(update(27,True))

    def test_groups_review_and_idempotence(self):
        key = self.add('alpha')
        self.add('alpha')
        self.add('beta','paid')
        self.add('slow',counts=(1,11,12))
        first = self.radar()
        self.assertEqual(first['new'],2)
        self.assertEqual(first['formats'][0]['status'],'lead')
        self.assertEqual(len(first['cards']),2)
        self.assertEqual(first['cards'][0]['growth']['ratio'],3)
        self.assertEqual(self.radar()['new'],0)
        self.add('gamma')
        again = self.radar()
        self.assertEqual(again['new'],1)
        self.assertEqual(again['formats'][0]['status'],'rising')
        self.assertEqual(again['formats'][0]['supporters'],['alpha','gamma'])
        self.assertEqual(len(again['history']),3)
        html = (self.root/'trends/index.html').read_text()
        self.assertIn('Growth radar',html)
        self.assertNotIn('<script>',html)
        for action in ('save','snooze','hide','reset'):
            result = self.radar(review=key,decision=action)
            card = next(c for c in result['cards'] if c['key']==key)
            self.assertEqual(card['decision'],action if action!='reset' else None)
            self.assertEqual(self.radar()['new'],0)
        with self.assertRaises(ValueError):
            self.radar(review='tiktok:missing',decision='save')

    def test_insufficient_data_and_unreviewed(self):
        self.add('alpha',counts=(10,20))
        self.add('beta')
        self.write('hook-audit',dict(records={}))
        data = self.radar()
        self.assertEqual(data['insufficient'],1)
        self.assertEqual(len(data['cards']),1)
        self.assertFalse(data['formats'])
