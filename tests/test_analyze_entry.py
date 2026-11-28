import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from analyze_entry import independent_ratio,profile_summary,check_rounds

class AnalysisTests(unittest.TestCase):
    def test_exact_two_rounds_and_record_totals(self):
        m=[dict(round=i,timing_records=2940,pmu_records=80,measured_records=2580) for i in (1,2)]
        check_rounds(m)
        with self.assertRaises(ValueError):check_rounds(m[:1])
        with self.assertRaises(ValueError):check_rounds([m[0],m[0]])
        m[1]['timing_records']=2900
        with self.assertRaises(ValueError):check_rounds(m)
    def test_independent_ratio_direction(self):
        self.assertEqual(independent_ratio([20]*5,[10]*5,100),(2,2,2))
        with self.assertRaises(ValueError):independent_ratio([0,1],[1,1],10)
    def test_profile_scope_and_unscaled_eligibility(self):
        rows=[dict(loops=4096,total_ns=409600,enabled_ns=100,running_ns=running,cycles=cycles,instructions=8192,branches=4096,branch_misses=0) for running,cycles in ((100,4096),(100,4096),(1,999999))]
        result=profile_summary(rows)
        self.assertEqual(result['time_per_validate_ns'],100)
        self.assertEqual(result['cycles_per_validate'],1)
        self.assertEqual(result['eligible'],2)
        self.assertEqual(result['excluded'],1)

if __name__=='__main__':unittest.main()
