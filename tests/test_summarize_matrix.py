import pathlib
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from summarize_matrix import summarize, compare, scale_diagnostics


class AnalysisTests(unittest.TestCase):
    def test_scale_extrapolation_is_descriptive_not_a_cache_claim(self):
        groups=[dict(dim=128,nq=4,nb=n,backend='ime-prepacked',total_median_ns=t,unstable=False)
                for n,t in ((32,10),(512,40),(8192,1040))]
        r=scale_diagnostics(groups)[0]
        self.assertEqual(r['prediction_ns'],520)
        self.assertEqual(r['actual_over_prediction'],2)
        self.assertEqual(r['relative_prediction_error'],-.5)
        groups[1]['total_median_ns']=1
        r=scale_diagnostics(groups)[0]
        self.assertFalse(r['positive_prediction'])
        self.assertIsNone(r['actual_over_prediction'])
    def rows(self,method,totals):
        return [dict(backend=method,dim=32,nq=1,nb=32,repetition=i,total_ns=t,calls_ns=t//2,
                     prepare_ns=t//4,release_ns=0,pack_ns=1,kernel_ns=2,minor_faults=i%2,
                     major_faults=0,voluntary_switches=0,involuntary_switches=i%2,
                     temperature_millic=60000+i,cpu_freq_khz=1800000,db_prepared_bytes=1024,
                     db_buffer_peak_bytes=1024) for i,t in enumerate(totals)]

    def test_summary_and_interference_keeps_all_samples(self):
        s=summarize(self.rows('ime-lifecycle',[100,200,300,400]))
        self.assertEqual(s['total_median_ns'],250)
        self.assertEqual(s['calls_median_ns'],125)
        self.assertEqual(s['call_unattributed_median_ns'],122)
        self.assertEqual(s['minor_fault_records'],2)
        self.assertEqual(s['no_os_event_records'],2)
        self.assertEqual(s['no_os_event_total_median_ns'],200)
        self.assertTrue(s['unstable'])

    def test_full_cost_ratio_uses_total_not_inner_call(self):
        rows={m:self.rows(m,[100,100,100]) for m in ('scalar','rvv-ref','rvv-accum','rvv-auto','ime-online','ime-prepacked','ime-lifecycle')}
        for r in rows['ime-lifecycle']:r['total_ns']=200
        result=compare(rows)
        by_name={r['contrast']:r for r in result}
        self.assertEqual(by_name['rvv_over_lifecycle']['ratio'],.5)
        self.assertEqual(by_name['rvv_over_prepacked']['ratio'],1)
        self.assertEqual(by_name['lifecycle_over_prepacked']['ratio'],2)
        for r in rows['scalar']:r['total_ns']=50
        by_name={r['contrast']:r for r in compare(rows)}
        self.assertEqual(by_name['best_baseline_over_prepacked']['ratio'],.5)
        self.assertEqual(by_name['best_baseline_over_prepacked']['numerator'],'scalar')
        self.assertEqual(by_name['rvv_over_prepacked']['ratio'],1)


if __name__=='__main__':unittest.main()
