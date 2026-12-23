from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from campaign import cta
from campaign.scripts import checksum, fingerprint
from production import audience
from production.engine.audio import timed_cues
from trends.__main__ import save
from trends.collect import read


class CampaignCTA(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name).resolve()
        self.home=self.folder/'campaigns'/'launch'
        self.package='a'*20
        self.name='ad-03-reels-A'
        self.variant=dict(id=self.name,blocks=[dict(spoken='First shot'),dict(track='VO',spoken='Try it.')])
        item=dict(variants=[self.variant])
        self.data=dict(name='Editor',revision='1',items=[item])
        brief=self.home/'scripts'/self.package/'briefs.json'
        brief.parent.mkdir(parents=True)
        save(brief,self.data)
        layout=dict(destination='editor.example',files={},scenes=[{},dict(layout='cta',split=1)])
        self.entry=(item,self.variant,layout)
        origin=dict(package=self.package,revision='1',campaign='launch',variant=self.name,
                    layout=layout,voice='voice',script=self.variant)
        save(self.folder/'product.json',dict(name='Editor'))
        video=self.home/'video.mp4'
        video.write_bytes(b'video')
        digest=checksum(video)
        self.cut=self.home/'cuts'/(self.name+'-'+fingerprint([origin,digest]))
        self.cut.mkdir(parents=True)
        video.rename(self.cut/video.name)
        save(self.cut/'inputs.json',origin)
        save(self.cut/'timeline.json',dict(variant=self.name,package=self.package,sha256=digest,
             frames=450,fps=30,brief_sha256=checksum(brief)))
        for k in ('voice.wav','subtitles.srt'):
            (self.cut/k).write_bytes(b'source')
        self.card=dict(source=self.cut.name,action='Open the editor',benefit='Restore your last edit',
                       moment='before you share',spoken_destination='editor dot example')
        self.config=dict(product='Editor',package=self.package,stories={self.name:self.card})
        save(self.home/'ad-cta.json',self.config)
        save(self.cut/'audience.json',self.report(6))
        self.render=Mock()

    def report(self,click,other=9,blockers=None,note='Too generic'):
        criteria={k:dict(score=click if k=='click' else other,note=note)
                  for k in set(audience.RUBRIC)|{'muted','pace'}}
        blockers=blockers or []
        score,passed=audience.score(criteria,blockers)
        files=[self.cut/k for k in ('video.mp4','timeline.json','voice.wav','subtitles.srt')]
        files.append(self.folder/'product.json')
        return dict(criteria=criteria,score=score,passed=passed,blockers=blockers,
                    hashes={p.name:checksum(p) for p in files},mode='sales',version=audience.VERSION)

    def attempt(self,click,**kw):
        return cta.outcome(self.cut,self.name,15,self.report(click,**kw))

    def improve(self,limit=3):
        return cta.improve(self.folder,self.home,self.package,self.data,self.entry,'voice',limit,self.render)

    def test_reuse_requires_exact_audit_and_unlinked_evidence(self):
        report = self.report(7)
        self.assertTrue(cta.verified(self.cut,self.folder,report))
        self.assertFalse(cta.eligible(report))
        self.assertTrue(cta.eligible(self.report(8)))
        for change in [dict(mode='editorial'), dict(passed=1), dict(version=0),
                       dict(blockers=''), dict(criteria={}), dict(hashes={})]:
            self.assertFalse(cta.verified(self.cut,self.folder,dict(report,**change)))
        original = self.cut/'voice.wav'
        replacement = self.folder/'matching.wav'
        original.rename(replacement)
        original.symlink_to(replacement)
        self.assertFalse(cta.verified(self.cut,self.folder,report))

    def test_feedback_changes_next_cut_until_both_scores_pass(self):
        original=deepcopy((self.data,self.entry))
        self.render.side_effect=[self.attempt(7,note='Missed the link'),self.attempt(8,other=8)]
        result=self.improve()
        self.assertEqual(result['status'],'ready_for_review')
        self.assertEqual(result['attempts'],2)
        history=read(Path(result['review']))['history']
        self.assertEqual([h['strategy'] for h in history],['original','action','destination'])
        for call in self.render.call_args_list:
            data,(_,variant,cfg)=call.args[3:5]
            self.assertIs(data['items'][0]['variants'][0],variant)
            self.assertEqual(self.variant['blocks'][:-1],variant['blocks'][:-1])
            self.assertEqual(cfg['scenes'][-1]['address'],'editor.example')
            block=variant['blocks'][-1]
            cues=timed_cues(block,cfg['scenes'][-1],10,15)
            self.assertEqual(' '.join(c[2] for c in cues),block['spoken'])
            self.assertEqual((cues[0][0],cues[-1][1]),(10,15))
            self.assertTrue(all(left[1]==right[0] for left,right in zip(cues,cues[1:])))
        self.assertEqual(original,(self.data,self.entry))

    def test_hold_and_cap_even_with_high_overall_score(self):
        self.render.return_value=self.attempt(7)
        result=self.improve()
        self.assertEqual((result['status'],result['reason'],result['attempts']),('held','attempt_limit',3))
        self.assertEqual(len({c.kwargs['revision']['strategy'] for c in self.render.call_args_list}),3)
        self.assertEqual(self.improve(1)['attempts'],1)
        for limit in (0,4):
            with self.assertRaises(ValueError):
                self.improve(limit)

    def test_skip_good_source_and_stop_on_non_cta_failures(self):
        save(self.cut/'audience.json',self.report(9))
        self.assertEqual(self.improve()['attempts'],0)
        self.render.assert_not_called()
        save(self.cut/'audience.json',self.report(6))
        for answer,reason in [(self.attempt(10,other=7),'overall_below_target'),
                              (self.attempt(9,blockers=['silent']),'blocked'),
                              (dict(error='unavailable',status='held'),'audit_unavailable')]:
            self.render.return_value=answer
            result=self.improve()
            self.assertEqual((result['reason'],result['status'],result['attempts']),(reason,'held',1))

    def test_reject_unrelated_source_new_destination_or_stale_audit(self):
        for change in (dict(source='../cuts/'+self.cut.name),dict(spoken_destination='other dot example'),
                       dict(action='x'*100),dict(voice='remote')):
            save(self.home/'ad-cta.json',dict(self.config,stories={self.name:dict(self.card,**change)}))
            with self.assertRaises(ValueError):
                self.improve()
        save(self.home/'ad-cta.json',self.config)
        (self.cut/'voice.wav').write_bytes(b'new')
        with self.assertRaisesRegex(ValueError,'stale'):
            self.improve()
        self.render.assert_not_called()

    def test_verified_offer_and_qualifier_only_on_closing_scene(self):
        self.card.update(offer='First project included.',qualifier='Account required')
        save(self.home/'ad-cta.json',self.config)
        self.render.return_value=self.attempt(9)
        self.improve()
        _,variant,layout=self.render.call_args.args[4]
        self.assertEqual(layout['scenes'][0],{'show_destination':True})
        self.assertEqual(self.entry[2]['scenes'][0],{})
        self.assertEqual(layout['scenes'][-1]['qualifier'],'Account required')
        self.assertIn('First project included.',variant['blocks'][-1]['spoken'])
        self.assertEqual(layout['scenes'][-1]['label'],self.card['benefit'])
        self.assertNotIn('offer',self.entry[2]['scenes'][-1])

    def test_invalid_audit_or_changed_voice_requires_a_new_source(self):
        with self.assertRaisesRegex(ValueError,'voice'):
            cta.improve(self.folder,self.home,self.package,self.data,self.entry,'other',1,self.render)
        save(self.cut/'audience.json',dict(self.report(9),score=1))
        with self.assertRaisesRegex(ValueError,'audit'):
            self.improve()
        self.render.assert_not_called()

    def test_feedback_selects_structure_without_importing_review_copy(self):
        card=dict(self.card,offer='First project included.')
        options=cta.proposals(card,'editor.example')
        for text,strategy in [('пассивный призыв','benefit'),('ссылка может быть упущена','destination'),
                              ('Copy this unrelated claim','action')]:
            key=cta.choose(options,text)
            self.assertEqual(key,strategy)
            self.assertNotIn(text,' '.join(options[key]))
        self.assertEqual(options['benefit'][:2],['Restore your last edit','before you share.'])
        self.assertEqual(options['destination'][0],'Visit editor dot example.')

    def test_guided_end_card_preserves_the_task_and_domain(self):
        card=dict(self.card,device='your laptop',action='Click Restore')
        ideas=cta.proposals(card,'editor.example')
        self.assertEqual(ideas['destination'],['On your laptop, open','editor dot example.',
            'Click Restore.','Restore your last edit','before you share.'])
        _,(_,variant,cfg)=cta.revise(self.data,self.entry,card,ideas['destination'])
        shot=cfg['scenes'][-1]
        self.assertEqual(shot['label'],'1. Open on your laptop')
        self.assertEqual(shot['button'],'2. Click Restore')
        self.assertNotEqual(shot['headline'],shot['lines'][0])
        self.assertEqual(variant['blocks'][-1]['overlay'],'editor.example')

    def test_landing_control_is_local_pinned_and_copied_with_the_shot(self):
        from production.engine import ad_picture
        from PIL import Image
        path=self.folder/'media'/'button.png'
        path.parent.mkdir()
        Image.new('RGB',(350,120),'navy').save(path)
        self.card.update(control=path.name,control_sha256=checksum(path),device='your laptop')
        save(self.home/'ad-cta.json',self.config)
        self.render.return_value=self.attempt(9)
        self.improve()
        _,_,cfg=self.render.call_args.args[4]
        shot=cfg['scenes'][-1]
        self.assertEqual(cfg['files'][path.name],checksum(path))
        with patch.object(ad_picture,'line'):
            frame=ad_picture.paint(ad_picture.panel(shot,path.parent),shot,1,None)
        self.assertEqual(frame.getpixel((420,320))[:3],(0,0,128))
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'image changed'):
            self.improve()
        self.render.assert_called_once()

    def test_repeatable_task_needs_a_prompt_and_an_observable_result(self):
        card=dict(self.card,test_title='Run a restore test',benefit='Delete a test line',
                  moment='then restore it from history')
        options=cta.proposals(card,'editor.example')
        _,(_,variant,cfg)=cta.revise(self.data,self.entry,card,options['destination'])
        shot=cfg['scenes'][-1]
        self.assertEqual(shot['headline'],'Run a restore test')
        self.assertEqual(shot['lines'],['Delete a test line','Then restore it from history'])
        self.assertEqual(shot['button'],card['action'])
        from production.engine import ad_picture
        with patch.object(ad_picture,'line') as draw:
            ad_picture.paint(ad_picture.panel(shot,self.folder),shot,1,None)
        self.assertEqual([c.args[3] for c in draw.call_args_list],
                         ['editor.example',card['action'],'1',shot['lines'][0],'2',shot['lines'][1]])
        self.assertIn('restore it from history',variant['blocks'][-1]['spoken'])
        with self.assertRaisesRegex(ValueError,'own closing card'):
            cta.proposals(dict(card,device='your laptop'),'editor.example')
