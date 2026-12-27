"""No model or network required for the media routing and evidence contract."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from production import parakeet,transcribe,vision,analyze_media,media_models
from trends import breakdown


class VisionMedia(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name).resolve()
        self.video=self.root/'clip.mp4'
        self.video.write_bytes(b'clip')

    def test_vision_ocr_priority_and_fallback(self):
        with patch.object(transcribe.sys,'platform','darwin'), \
                patch.object(transcribe.frames,'sample',return_value=(1,np.zeros((1,480,270,3),dtype=np.uint8))), \
                patch.object(transcribe,'recognize',side_effect=[[[]],None,[[]],None]) as engine:
            result=transcribe.screen(self.video,'en','auto',self.root)
            self.assertEqual(result['source'],'apple')
            self.assertEqual(engine.call_count,1)
            result=transcribe.screen(self.video,'en','auto',self.root)
            self.assertEqual(result['source'],'tesseract')
            self.assertEqual(result['warnings'],['apple_needs_language'])
            self.assertEqual(transcribe.screen(self.video,'en','apple',self.root)['status'],'needs_language')

    def test_overlay_variations_without_number_loss(self):
        def row(text):
            return dict(text=text,zone='middle',confidence=.91)
        lines=transcribe.merge_lines([(0,[row('Day: working from home 1')]),
            (1,[row('Day:working from home 1')]),(2,[row('Day: working from home 1')]),
            (3,[row('Day: working from home 2')]),(4,[]),(5,[row('Day: working from home 2')])])
        self.assertEqual([r['sightings'] for r in lines],[3,1,1])
        self.assertEqual(lines[0]['text'],'Day: working from home 1')
        self.assertEqual(len(lines[0]['variants']),2)

    def test_audio_keeps_all_words_and_focuses_on_prominent_cue(self):
        samples=np.full(3*16000,100,dtype='<i2')
        samples[16000:32000]=2000
        wav=self.root/'audio.wav'
        with wave.open(str(wav),'wb') as file:
            file.setparams((1,2,16000,0,'NONE','not compressed'))
            file.writeframes(samples.tobytes())
        words=[dict(start=i,end=i+.4,text=word) for i,word in enumerate(['hello','louder','bye'])]
        rows=parakeet.phrases(words,3,wav)
        self.assertEqual([r['prominent'] for r in rows],[False,True,False])
        self.assertEqual([w for r in rows for w in r['words']],words)
        self.assertTrue(all(w['text'] in transcribe.srt(rows) for w in words))
        # Ultra occasionally places two words on the same 80ms tick.
        overlap=[dict(start=0,end=.4,text='alpha'),dict(start=.32,end=.4,text='beta')]
        self.assertEqual(parakeet.phrases(overlap,3,wav)[0]['text'],'alpha beta')
        with self.assertRaises(ValueError):
            parakeet.phrases([overlap[0],dict(overlap[1],start=.1)],3,wav)
        with self.assertRaises(ValueError):
            parakeet.phrases(words[::-1],3,wav)

    def test_ultra_fallback_only_on_auto(self):
        with patch.object(transcribe,'decode',side_effect=[ValueError(),([{'text':'ok'}],'apple'),ValueError()]):
            args=(self.video,3,[dict(codec_type='audio')],'en')
            opts=(None,self.root,('/bin/test','/models'))
            res=transcribe.speech(*args,'auto',*opts)
            self.assertEqual(res['source'],'apple')
            self.assertIn('parakeet_asr_failed',res['warnings'])
            self.assertEqual(transcribe.speech(*args,'parakeet',*opts)['status'],'asr_failed')

    def test_frame_selection_and_mapping(self):
        self.assertEqual(vision.indices(1,[]),[0])
        times=vision.indices(80,[5,12,17])
        self.assertEqual((times[0],times[-1]),(0,79))
        self.assertEqual(len(set(times)),6)
        raw=b'{"index":0,"text":"First."}\n{"index":1,"text":"Final."}'
        self.assertEqual(vision.parse(raw,[0,79])[1]['start'],19.75)
        for invalid in (raw.replace(b'1',b'0'),raw.splitlines()[0],b''):
            with self.assertRaises(ValueError):
                vision.parse(invalid,[0,79])

    def test_scene_cache_is_separate_and_scoped(self):
        (self.root/'product.json').write_text('{"vision":"/other/model"}')
        with patch.dict('os.environ',{},clear=True):
            self.assertEqual(media_models.config(self.root),(None,None))
        model=self.root/'model'
        model.write_bytes(b'one')
        with patch.object(media_models,'config',return_value=(None,(model,model))), \
             patch.object(analyze_media,'preflight'), \
             patch.object(transcribe,'probe',return_value=(3,[])), \
             patch.object(transcribe,'screen',return_value=dict(status='ok',changes=[])), \
             patch.object(vision,'describe',return_value=dict(status='ok',scenes=[])) as describe:
            args=(self.root,self.video,'en','auto','auto')
            self.assertEqual(analyze_media.extract(*args,vlm='off')[0]['vision']['status'],'disabled')
            describe.assert_not_called()
            self.assertEqual(analyze_media.extract(*args,vlm='auto')[1],['speech','screen'])
            self.assertEqual(analyze_media.extract(*args,vlm='auto')[1],['speech','screen','vision'])
            model.write_bytes(b'different')
            self.assertEqual(analyze_media.extract(*args,vlm='auto')[1],['speech','screen'])
            self.assertEqual(describe.call_count,2)

    def test_visual_refs_and_quiet_speech(self):
        data=dict(partial=False,duration=4,source=None,
                  speech=dict(segments=[dict(start=0,end=1,text='quiet',prominent=False),
                                        dict(start=1,end=2,text='question?',prominent=True)]),
                  screen=dict(lines=[],changes=[]),
                  vision=dict(scenes=[dict(start=0,end=0,text='A person waves.')]))
        answer=dict(device='sketch',findings=[dict(kind='hook',text='A gesture.',refs=['V1'])])
        with patch.object(transcribe,'native',return_value=answer) as native:
            result=breakdown.analyze(self.root,data,{},'apple')
            prompt=json.loads(native.call_args.kwargs['data'])['prompt']
            self.assertNotIn('quiet',prompt)
            self.assertIn('A person waves.',prompt)
            self.assertEqual(result['ai']['omitted_quieter'],['S1'])
            self.assertEqual(result['device'],'sketch')
            self.assertEqual(result['evidence'][0]['text'],'quiet')
            answer['findings'][0]['refs']=['S1']
            self.assertEqual(breakdown.analyze(self.root,data,{},'apple')['ai']['status'],'invalid_response')

    def test_constrained_decoding_has_only_current_ids(self):
        sample=dict(opening=False,evidence=[['V4',6,6,'Desk'],['O2',7,8,'Text']])
        fields=breakdown.review_schema(sample)['properties']
        self.assertEqual(fields['device']['enum'],[None])
        ref=fields['structure']['properties']['refs']
        self.assertEqual(ref['items']['enum'],['O2','V4'])
        self.assertEqual(ref['maxItems'],4)
        self.assertFalse(fields['structure']['additionalProperties'])

    def test_detail_pass_keeps_wide_and_fails_back_to_it(self):
        from production.vision_detail import positions,combine
        rows=[dict(start=t,end=t,text='Wide') for t in (0,1,3,5,7,9)]
        wide=dict(scenes=rows,status='ok')
        self.assertEqual(positions(rows),[7,9])
        self.assertEqual(positions(rows[:3]),[])
        result=combine(wide,dict(status='ok',scenes=[dict(start=9,text='Zoom')]))
        self.assertEqual(result['scenes'][-1]['wide_text'],'Wide')
        self.assertEqual(result['scenes'][-1]['text'],'Zoom')
        self.assertEqual(result['scenes'][-1]['start'],9)
        self.assertEqual(wide['scenes'][-1]['text'],'Wide')
        failed=combine(wide,dict(status='timeout',scenes=[]))
        self.assertEqual(failed['scenes'],rows)
        self.assertEqual(failed['detail_status'],'timeout')
