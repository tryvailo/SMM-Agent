import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from production.engine import narration as n


class Narration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.product=self.root/'.smm-agent/products/demo'
        self.product.mkdir(parents=True)
        self.args=argparse.Namespace(voice_provider=None,voice=None,plan_only=False)

    def test_presence_check_local_scope_and_preview(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
            self.assertFalse(n.available(self.product))
            (self.root/'.env').write_text('OPENAI_API_KEY="dummy"')
            self.assertTrue(n.available(self.product))
        self.args.plan_only=True
        with patch.object(n,'available',side_effect=AssertionError):
            n.choose(self.product,self.args)
        self.assertIsNone(n.selection(self.args))

    def test_interactive(self):
        for key,answer,expected in [(True,'','openai'),(True,'1','openai'),(True,'2','local'),(False,'1','local')]:
            self.args.voice_provider=None
            stdin=io.StringIO(answer+'\n')
            stdin.isatty=lambda:True
            with patch.object(n,'available',return_value=key),patch('sys.stdin',stdin),patch('sys.stderr',io.StringIO()):
                n.choose(self.product,self.args)
            self.assertEqual(self.args.voice_provider,expected)

    def test_background_needs_explicit_choice_when_key_present(self):
        with patch.object(n,'available',return_value=True),patch('sys.stdin',io.StringIO()):
            with self.assertRaisesRegex(ValueError,'Choose'):n.choose(self.product,self.args)
            self.args.voice_provider='local'
            n.choose(self.product,self.args)
            self.assertIsNone(n.selection(self.args))

    def test_cache_and_error(self):
        self.args.voice_provider='openai'
        task=dict(text='Hello.',output=str(self.root/'line.wav'))
        with patch.object(n.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'\x01\x02'*24000)) as call:
            for _ in range(2):n.remote([task],self.product,n.selection(self.args))
            self.assertEqual(call.call_count,1)
            self.assertEqual(set(json.loads(call.call_args.kwargs['input'])),{'model','voice','text'})
            with wave.open(task['output']) as f:self.assertEqual((f.getframerate(),f.getnframes()),(24000,24000))
            self.args.voice='ash'
            n.remote([task],self.product,n.selection(self.args))
            self.assertEqual(call.call_count,2)
            call.return_value=subprocess.CompletedProcess([],1,b'')
            with self.assertRaises(ValueError):n.remote([dict(task,text='Changed')],self.product,n.selection(self.args))
            self.assertEqual(call.call_count,3)
