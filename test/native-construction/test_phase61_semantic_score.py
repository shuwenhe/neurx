"""Semantic scoring must keep truncation and missing results visible."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
class SemanticScoreTest(unittest.TestCase):
    def test_synthetic35_is_scored_separately(self):
        import json
        manifest=json.loads((ROOT/'artifact/acceptance/phase6_1/semantic_60/synthetic_35/manifest.json').read_text())
        results=[{'id':s['id'],'text':s['expected'],'finish_reason':'eos','exit':0} for s in manifest['samples']]
        result=self.load().score(manifest,results,dataset='synthetic_35')
        self.assertEqual(result['status'],'SCORED');self.assertEqual(result['overall_accuracy'],1.0)
        self.assertEqual(result['dataset'],'synthetic_35')
        self.assertEqual(self.load().score(manifest,results)['status'],'INCOMPLETE_DATASET')
    def test_real25_profile_does_not_require_full60_categories(self):
        rows=[]
        for category,count in {'real_objects':15,'complex_scenes':10}.items():
            for _ in range(count):
                i=len(rows);rows.append({'id':f's{i}','category':category,'image':f'{i}.png','sha256':f'{i:064x}','dimensions':[1,1],'prompt':'q','expected':'x','acceptable_answers':['x'],'normalization':'strip and casefold','max_pixels':65536,'max_new_tokens':64,'decoding':'greedy'})
        result=self.load().score({'status':'COMPLETE','samples':rows},[],dataset='real_25')
        self.assertEqual(result['status'],'INCOMPLETE_RESULTS')
    def load(self):
        path=ROOT/'scripts/qwen36_phase61_semantic_score.py'
        self.assertTrue(path.is_file(),'semantic scorer is missing')
        spec=importlib.util.spec_from_file_location('semantic_score',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
    def samples(self):
        return {'status':'INCOMPLETE','samples':[{'id':'ocr','category':'ocr','expected':'HELLO','acceptable_answers':['HELLO'],'normalization':'strip and casefold'},{'id':'color','category':'geometry','expected':'red','acceptable_answers':['red'],'normalization':'strip and casefold'}]}
    def test_truncated_correct_text_is_not_success(self):
        result=self.load().score(self.samples(),[{'id':'ocr','text':' hello ','finish_reason':'eos','exit':0},{'id':'color','text':'red','finish_reason':'truncated','exit':0}])
        self.assertEqual(result['status'],'INCOMPLETE_DATASET')
        self.assertEqual(result['scored_correct'],1)
        self.assertEqual(result['strict_correct'],0)
        self.assertEqual(result['ocr']['normalized_exact'],1)
        self.assertEqual(result['ocr']['cer'],0.0)
        self.assertEqual(result['categories']['ocr']['accuracy'],1.0)
        self.assertEqual(result['categories']['geometry']['accuracy'],0.0)
        self.assertEqual(result['categories']['ocr']['strict_accuracy'],0.0)
        self.assertEqual(result['truncated'],1)
        self.assertEqual(result['rows'][0]['raw_exact'],False)
        self.assertEqual(result['rows'][0]['normalized_match'],True)
        self.assertEqual(result['rows'][0]['cer'],0)
        self.assertEqual(result['rows'][1]['success'],False)
    def test_missing_and_duplicate_results_are_not_hidden(self):
        mod=self.load();result=mod.score(self.samples(),[{'id':'ocr','text':'HELLO','finish_reason':'eos','exit':0}])
        self.assertEqual(result['missing'],1);self.assertEqual(result['rows'][1]['status'],'MISSING')
        with self.assertRaises(ValueError):mod.score(self.samples(),[{'id':'ocr'},{'id':'ocr'}])
        with self.assertRaises(ValueError):mod.score(self.samples(),[{'id':'unknown'}])
    def test_complete_dataset_rejects_duplicate_images(self):
        rows=[]
        for category,count in {'geometry':10,'ocr':15,'real_objects':15,'complex_scenes':10,'special_size':10}.items():
            for _ in range(count):
                i=len(rows);rows.append({'id':f's{i}','category':category,'expected':'x','acceptable_answers':['x'],'normalization':'strip and casefold','sha256':'0'*64})
        with self.assertRaises(ValueError):self.load().score({'status':'COMPLETE','samples':rows},[])
    def test_unknown_normalization_is_rejected(self):
        manifest=self.samples();manifest['samples'][0]['normalization']='remove punctuation'
        with self.assertRaises(ValueError):self.load().score(manifest,[])
    def test_empty_and_runtime_error_are_counted(self):
        result=self.load().score(self.samples(),[{'id':'ocr','text':'','finish_reason':'eos','exit':0},{'id':'color','text':'','finish_reason':'error','exit':1}])
        self.assertEqual(result['empty_output'],2)
        self.assertEqual(result['runtime_errors'],1)
        self.assertEqual(result['scored_correct'],0)
    def test_invalid_utf8_counts_as_failure(self):
        result=self.load().score(self.samples(),[{'id':'ocr','text':'','finish_reason':None,'exit':0,'stdout_hex_on_decode_error':'ff'}])
        self.assertEqual(result['rows'][0]['status'],'ERROR')
        self.assertEqual(result['runtime_errors'],1)
if __name__=='__main__':unittest.main()
