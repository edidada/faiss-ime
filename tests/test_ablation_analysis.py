import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from analyze_ablation import effects
class AnalysisTest(unittest.TestCase):
 def test_factorial_ratios(self):
  cells={key:dict(calls_median_ns=value,cv_calls=0,frequency_unstable=False) for key,value in [(('same','rolling'),10),(('same','retained'),20),(('distinct','rolling'),30),(('distinct','retained'),80)]}
  result=effects(cells)
  self.assertEqual(result['query_effect_rolling'],3);self.assertEqual(result['query_effect_retained'],4)
  self.assertEqual(result['output_effect_same'],2);self.assertAlmostEqual(result['output_effect_distinct'],8/3)
  self.assertAlmostEqual(result['interaction_ratio'],4/3);self.assertFalse(result['unstable'])
  cells['same','rolling']['cv_calls']=.2;self.assertTrue(effects(cells)['unstable'])
if __name__=='__main__':unittest.main()
