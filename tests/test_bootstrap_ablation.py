import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from bootstrap_ablation import interval
class BootstrapTest(unittest.TestCase):
 def test_pairing_and_reproducibility(self):
  self.assertEqual(interval([2,4,6,8],[1,2,3,4],draws=200),(2,2,2))
  a=interval([2,5,6,10],[1,2,3,4],draws=200)
  self.assertEqual(a,interval([2,5,6,10],[1,2,3,4],draws=200))
  self.assertLessEqual(a[1],a[0]);self.assertGreaterEqual(a[2],a[0])
if __name__=='__main__':unittest.main()
