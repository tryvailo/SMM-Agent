"""Small local fixtures. Never open an account or start a model."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from production.transcribe import parse, srt, speech, merge_lines
from production.frames import ocr
import numpy as np

SRT = '1\n00:00:00,000 --> 00:00:01,900\nКак найти файл?\n\n2\n00:00:02,000 --> 00:00:04,000\nOpen history.\n'


class MediaTests(unittest.TestCase):
    def test_formats_and_order(self):
        rows = parse(SRT,4)
        self.assertEqual(parse(srt(rows),4),rows)
        self.assertEqual(parse('WEBVTT\n\n'+SRT.replace(',','.'),4),rows)
        self.assertEqual(parse('00:01.000 --> 00:02.000 align:start\n<b>Test</b>',3)[0]['text'],'Test')
        for bad in ['junk', SRT.replace('02,000','00,500'), SRT.replace('04,000','09,000')]:
            with self.assertRaises(ValueError):
                parse(bad,4)

    def test_ocr_lines_and_numbers(self):
        raw='level\n5\t1\t1\t1\t1\t1\t4\t96\t10\t40\t90\tSave\n5\t1\t1\t1\t1\t2\t45\t96\t24\t40\t84\t42\n'
        with patch('production.frames.subprocess.run') as proc:
            proc.return_value.stdout=raw.encode()
            image=np.zeros((80,45,3),dtype=np.uint8)
            self.assertNotIn('lines',ocr(image))
            lines=ocr(image,include_text=True)['lines']
        self.assertEqual(lines[0]['text'],'Save 42')
        self.assertEqual(lines[0]['zone'],'top')
        groups=merge_lines([(0,lines),(1,lines),(2,[]),(3,lines)])
        self.assertEqual([(x['start'],x['end']) for x in groups],[(0,1),(3,3)])

    def test_sidecar_precedence_and_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'a.mp4'
            path.with_suffix('.srt').write_text(SRT)
            with patch('production.transcribe.decode') as decode:
                full=speech(path,4,[{'codec_type':'audio'}],'ru','auto',None,Path(tmp))
                self.assertEqual(full['source'],'srt')
                decode.assert_not_called()
                decode.return_value=([dict(start=0,end=12,text='Full')],'whisper')
                partial=speech(path,12,[{'codec_type':'audio'}],'ru','auto',None,Path(tmp))
                self.assertEqual(len(partial['segments']),1)
                self.assertEqual(partial['source'],'whisper')
                self.assertIn('partial_captions',partial['warnings'])
            path.with_suffix('.srt').write_text('bad')
            self.assertEqual(speech(path,4,[],'ru','auto',None,Path(tmp))['status'],'no_audio')

    def test_whisper_adapter_and_cleanup(self):
        from production import transcribe
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def mock_tool(cmd,timeout):
                if cmd[0]=='ffmpeg':
                    self.assertIn('16000',cmd)
                    self.assertIn('pcm_s16le',cmd)
                    Path(cmd[-1]).write_bytes(b'test')
                else:
                    self.assertEqual(cmd[0],'/local/whisper-cli')
                    Path(cmd[-1]+'.srt').write_text(SRT)
            with patch.object(transcribe,'tool',side_effect=mock_tool):
                args=(folder/'video.mp4',4,'ru','whisper',('/local/whisper-cli','/local/model'),folder)
                rows,source=transcribe.decode(*args)
                self.assertEqual((len(rows),source),(2,'whisper'))
                self.assertFalse((folder/'speech.wav').exists())
                with patch.object(transcribe,'parse',side_effect=ValueError):
                    with self.assertRaises(ValueError):
                        transcribe.decode(*args)
                self.assertFalse((folder/'speech.wav').exists())

    def test_missing_language_and_model(self):
        from production import transcribe
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            movie=folder/'a.mp4'
            movie.with_suffix('.srt').write_text(SRT.replace('Как найти файл?', 'Which version did you send?'))
            result=speech(movie,4,[dict(codec_type='audio')],'ru','whisper',None,folder)
            self.assertEqual(result['status'],'needs_model')
            self.assertIn('caption_language_mismatch',result['warnings'])
            with patch.object(transcribe.frames,'sample',return_value=(1,np.zeros((4,480,270,3),dtype=np.uint8))), \
                    patch.object(transcribe,'tool',return_value=b'eng'):
                self.assertEqual(transcribe.screen(movie,'ru','tesseract',folder)['status'],'needs_language')

    def test_cache_separates_media_and_captions(self):
        from production import analyze_media as mod
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            video=folder/'v.mp4'
            video.write_bytes(b'fixture')
            sub=video.with_suffix('.srt')
            sub.write_text(SRT)
            with patch.object(mod.tr,'probe',return_value=(4,[])), \
                 patch.object(mod.tr,'screen',return_value=dict(status='ok')) as ocr:
                args=(folder,video,'ru','off','auto')
                self.assertFalse(mod.extract(*args)[1])
                self.assertEqual(mod.extract(*args)[1],['speech','screen'])
                sub.write_text(SRT.replace('файл','отчёт'))
                self.assertEqual(mod.extract(*args)[1],['screen'])
                ocr.assert_called_once()
                video.write_bytes(b'changed')
                self.assertFalse(mod.extract(*args)[1])
                self.assertFalse(mod.extract(*args,refresh=True)[1])

    def test_linked_id_required_before_decoding(self):
        from production.analyze_media import run
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            (folder/'product.json').write_text('{"name":"Test"}')
            (folder/'media').mkdir()
            (folder/'media/a.mp4').write_bytes(b'dummy')
            with self.assertRaisesRegex(ValueError,'linked media'):
                run(folder,'a.mp4',post='tiktok:123456789000')
            (folder/'media/a.srt').symlink_to(folder/'product.json')
            with self.assertRaisesRegex(ValueError,'links'):
                speech(folder/'media/a.mp4',4,[],'en','off',None,folder)
