"""Semantic scoring must keep truncation and missing results visible."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
class SemanticScoreTest(unittest.TestCase):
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
    def test_unknown_normalization_is_rejected(self):
        manifest=self.samples();manifest['samples'][0]['normalization']='remove punctuation'
        with self.assertRaises(ValueError):self.load().score(manifest,[])
    def test_empty_and_runtime_error_are_counted(self):
        result=self.load().score(self.samples(),[{'id':'ocr','text':'','finish_reason':'eos','exit':0},{'id':'color','text':'','finish_reason':'error','exit':1}])
        self.assertEqual(result['empty_output'],2)
        self.assertEqual(result['runtime_errors'],1)
        self.assertEqual(result['scored_correct'],0)
if __name__=='__main__':unittest.main()
