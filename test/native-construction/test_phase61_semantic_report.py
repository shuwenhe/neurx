"""The report must count failures and leave unmeasured timings unavailable."""
import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[2]
class ReportTest(unittest.TestCase):
    def test_counts_all_rows_and_missing_timings(self):
        spec=importlib.util.spec_from_file_location('report',ROOT/'scripts/qwen36_phase61_semantic_report.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        rows=[{'id':'color_red','success':True,'status':'COMPLETE','finish_reason':'eos','text':'red'}, {'id':'shape_circle','success':False,'status':'ERROR','finish_reason':None,'text':''}]
        result=m.summarize(rows,[])
        self.assertEqual(result['color_accuracy'],1);self.assertEqual(result['geometry_accuracy'],0)
        self.assertEqual(result['runtime_error_rate'],.5);self.assertEqual(result['eos_rate'],.5)
        self.assertIsNone(result['ttft_p50_s'])
    def test_ocr_rates_include_unsuccessful_samples(self):
        spec=importlib.util.spec_from_file_location('report',ROOT/'scripts/qwen36_phase61_semantic_report.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        rows=[{'id':'ocr_0','category':'ocr','status':'COMPLETE','success':True,'raw_exact':True,'normalized_match':True,'finish_reason':'eos','text':'X'}, {'id':'ocr_1','category':'ocr','status':'TRUNCATED','success':False,'raw_exact':True,'normalized_match':True,'finish_reason':'truncated','text':'X'}]
        result=m.summarize(rows,[])
        self.assertEqual(result['ocr_exact_match_rate'],.5);self.assertEqual(result['ocr_normalized_match_rate'],.5)
