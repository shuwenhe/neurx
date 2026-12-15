"""Check harness parsing and fixture validation with a deterministic stub."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import json
import subprocess
import sys
import unittest
from unittest.mock import patch
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
class SemanticRunnerTest(unittest.TestCase):
    def test_resume_requires_same_manifest_binary_and_model(self):
        mod=self.load()
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'run';meta={'manifest_sha256':'a','binary_sha256':'b','model_config_sha256':'c','dataset':'synthetic_35'}
            mod.prepare_output(out,meta,False)
            mod.prepare_output(out,meta,True)
            with self.assertRaises(ValueError):mod.prepare_output(out,{**meta,'binary_sha256':'changed'},True)
            with self.assertRaises(FileExistsError):mod.prepare_output(out,meta,False)
    def test_synthetic35_validation_is_separate_from_full60(self):
        mod=self.load();manifest=json.loads((ROOT/'artifact/acceptance/phase6_1/semantic_60/synthetic_35/manifest.json').read_text())
        self.assertEqual(len(mod.validate_manifest(manifest, 'synthetic_35')),35)
        with self.assertRaises(ValueError):mod.validate_manifest(manifest, 'full_60')
        manifest['samples'][-1]['sha256']=manifest['samples'][0]['sha256']
        with self.assertRaises(ValueError):mod.validate_manifest(manifest, 'synthetic_35')
    def load(self):
        path=ROOT/'scripts/qwen36_phase61_semantic_run.py';self.assertTrue(path.is_file(),'semantic runner is missing')
        spec=importlib.util.spec_from_file_location('semantic_run',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
    def test_observed_eos_and_transport_newline(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);img=d/'i.png';img.write_bytes(b'fixture');binary=d/'stub';binary.write_text('#!/bin/sh\nprintf " red\\n"\nprintf "generated_tokens=1 ttft_s=1.25 decode_tokens_per_s=2.5 finish_reason=eos\\n" >&2\n');binary.chmod(0o755)
            sample={'id':'x','sha256':hashlib.sha256(b'fixture').hexdigest(),'prompt':'question','max_new_tokens':4,'max_pixels':65536}
            result=self.load().run_sample(binary,'model',img,sample,telemetry=False)
            self.assertEqual(result['exit'],0);self.assertEqual(result['text'],' red');self.assertEqual(result['finish_reason'],'eos');self.assertEqual(result['generated_tokens'],1);self.assertEqual(result['ttft_s'],1.25)
    def test_missing_nvidia_smi_does_not_abandon_child(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);img=d/'i.png';img.write_bytes(b'fixture');binary=d/'stub';binary.write_text('#!/bin/sh\n/bin/sleep 2\nprintf " red\\n"\nprintf "generated_tokens=1 ttft_s=1 finish_reason=eos\\n" >&2\n');binary.chmod(0o755)
            sample={'id':'x','sha256':hashlib.sha256(b'fixture').hexdigest(),'prompt':'q','max_new_tokens':4,'max_pixels':65536}
            with patch.dict('os.environ',{'PATH':''}):result=self.load().run_sample(binary,'model',img,sample,telemetry=True)
            self.assertEqual(result['exit'],0);self.assertEqual(result['text'],' red');self.assertIsNone(result['sampled_peak_process_gpu_mib'])
    def test_invalid_utf8_is_not_silently_scored(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);img=d/'i.png';img.write_bytes(b'fixture');binary=d/'stub';binary.write_bytes(b'#!/bin/sh\nprintf "\\377"\nprintf "generated_tokens=1 finish_reason=eos\\n" >&2\n');binary.chmod(0o755)
            sample={'id':'x','sha256':hashlib.sha256(b'fixture').hexdigest(),'prompt':'q','max_new_tokens':4,'max_pixels':65536}
            result=self.load().run_sample(binary,'model',img,sample,telemetry=False)
            self.assertIsNone(result['stdout_raw']);self.assertEqual(result['stdout_hex_on_decode_error'],'ff');self.assertIsNone(result['finish_reason'])
    def test_complete_manifest_rejects_duplicate_image_hashes(self):
        mod=self.load();counts={'geometry':10,'ocr':15,'real_objects':15,'complex_scenes':10,'special_size':10};rows=[]
        for category,count in counts.items():
            for _ in range(count):
                i=len(rows);rows.append({'id':f's{i}','category':category,'image':f'{i}.png','sha256':f'{i:064x}','dimensions':[256,256],'prompt':'q','expected':'x','acceptable_answers':['x'],'normalization':'strip and casefold','max_pixels':65536,'max_new_tokens':64,'decoding':'greedy'})
        mod.validate_manifest({'status':'COMPLETE','samples':rows})
        rows[0]['normalization']='unknown'
        with self.assertRaises(ValueError):mod.validate_manifest({'status':'COMPLETE','samples':rows})
        rows[0]['normalization']='strip and casefold'
        rows[-1]['sha256']=rows[0]['sha256']
        with self.assertRaises(ValueError):mod.validate_manifest({'status':'COMPLETE','samples':rows})
    def test_manifest_dimensions_are_checked_before_run(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);rows=[];counts={'geometry':10,'ocr':15,'real_objects':15,'complex_scenes':10,'special_size':10}
            for category,count in counts.items():
                for _ in range(count):
                    i=len(rows);path=d/f'{i}.png';Image.new('RGB',(1,1),(i,0,0)).save(path)
                    rows.append({'id':f's{i}','category':category,'image':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'dimensions':[1,1],'prompt':'q','expected':'x','acceptable_answers':['x'],'normalization':'strip and casefold','max_pixels':65536,'max_new_tokens':64,'decoding':'greedy'})
            rows[0]['dimensions']=[2,1];manifest=d/'manifest.json';manifest.write_text(json.dumps({'status':'COMPLETE','samples':rows}));out=d/'results'
            run=subprocess.run([sys.executable,str(ROOT/'scripts/qwen36_phase61_semantic_run.py'),str(manifest),str(d/'binary'),str(d/'model'),str(out)],capture_output=True,text=True)
            self.assertNotEqual(run.returncode,0);self.assertIn('fixture dimensions mismatch',run.stderr);self.assertFalse(out.exists())
    def test_incomplete_manifest_is_rejected_before_creating_output(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);manifest=d/'manifest.json';manifest.write_text(json.dumps({'status':'INCOMPLETE','samples':[]}));out=d/'results'
            run=subprocess.run([sys.executable,str(ROOT/'scripts/qwen36_phase61_semantic_run.py'),str(manifest),str(d/'binary'),str(d/'model'),str(out)],capture_output=True,text=True)
            self.assertNotEqual(run.returncode,0);self.assertIn('complete 60-sample',run.stderr);self.assertFalse(out.exists())
    def test_wrong_image_hash_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);img=d/'i.png';img.write_bytes(b'fixture');sample={'id':'x','sha256':'wrong','prompt':'q','max_new_tokens':4,'max_pixels':65536}
            with self.assertRaises(ValueError):self.load().run_sample(d/'nonexistent','model',img,sample,telemetry=False)
if __name__=='__main__':unittest.main()
