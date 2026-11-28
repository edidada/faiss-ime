import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from analyze_rq1 import threshold
class ModelTest(unittest.TestCase):
    def test_strict_boundary_and_no_amortization(self):
        self.assertEqual(threshold(100,5,10,10),19)
        self.assertIsNone(threshold(100,10,10,10))
        self.assertIsNone(threshold(100,11,10,10))
        self.assertEqual(threshold(5,5,10,10),1)
if __name__=='__main__':unittest.main()
