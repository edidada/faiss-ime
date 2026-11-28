#!/usr/bin/env python3
import argparse,collections,csv,hashlib,json,pathlib,statistics
from ablation_data import validate
def percentile(values,q):
 values=sorted(values);i=(len(values)-1)*q;lo=int(i);hi=min(lo+1,len(values)-1)
 return values[lo]+(values[hi]-values[lo])*(i-lo)
def load(path):
 manifest=json.loads((path/'run-manifest.json').read_text());payload=(path/'samples.jsonl').read_bytes()
 if hashlib.sha256(payload).hexdigest()!=manifest['samples_sha256']:raise ValueError('raw SHA mismatch')
 records=[json.loads(x) for x in payload.splitlines()]
 if len(records)!=manifest['raw_records']:raise ValueError('raw count mismatch')
 grouped=validate(records,manifest['experiment']);rows=[]
 for key,group in sorted(grouped.items()):
  samples=[r for r in group if not r['warmup']]
  median=lambda k:statistics.median(r[k] for r in samples)
  total=[r['total_ns'] for r in samples];calls=[r['calls_ns'] for r in samples]
  frequencies={r[k] for r in samples for k in ('frequency_before_khz','frequency_after_khz')}
  row=dict(zip(('dim','nq','nb','reuse','method','query_mode','output_mode'),key))
  row.update(count=len(samples),total_median_ns=median('total_ns'),calls_median_ns=median('calls_ns'),setup_median_ns=median('setup_ns'),release_median_ns=median('release_ns'),
   pack_median_ns=median('pack_ns'),kernel_median_ns=median('kernel_ns'),minor_faults_median=median('minor_faults'),major_faults_median=median('major_faults'),
   voluntary_switches_median=median('voluntary_switches'),involuntary_switches_median=median('involuntary_switches'),
   total_p05_ns=percentile(total,.05),total_p95_ns=percentile(total,.95),calls_p05_ns=percentile(calls,.05),calls_p95_ns=percentile(calls,.95),
   cv_total=statistics.stdev(total)/statistics.mean(total),cv_calls=statistics.stdev(calls)/statistics.mean(calls),
   frequency_min_khz=min(frequencies),frequency_max_khz=max(frequencies),frequency_unstable=len(frequencies)!=1 or min(frequencies)<0)
  for k in ('extra_db_bytes','transient_db_peak_bytes','db_buffer_peak_bytes','active_query_bytes','active_output_bytes','query_capacity_bytes','output_capacity_bytes','active_reference_bytes','reference_capacity_bytes'):
   row[k]=samples[0][k]
  rows.append(row)
 return manifest,rows

def allocation(rows):
 groups=collections.defaultdict(dict)
 for r in rows:groups[r['dim'],r['nq'],r['nb'],r['reuse']][r['method']]=r
 out=[]
 for shape,g in sorted(groups.items()):
  online,workspace,pre,reserved=[g[k] for k in ('ime-online','ime-workspace','ime-prepacked','ime-online-reserved')]
  best=min((g[k] for k in ('rvv-ref','rvv-accum','rvv-auto')),key=lambda x:x['total_median_ns'])
  row=dict(zip(('dim','nq','nb','reuse'),shape))
  row.update(online_over_workspace=online['total_median_ns']/workspace['total_median_ns'],workspace_over_prepacked=workspace['total_median_ns']/pre['total_median_ns'],
   reserved_over_online=reserved['total_median_ns']/online['total_median_ns'],best_rvv=best['method'],
   prepacked_speedup=best['total_median_ns']/pre['total_median_ns'],
   online_minor_faults_per_call=online['minor_faults_median']/shape[3],workspace_minor_faults_per_call=workspace['minor_faults_median']/shape[3],prepacked_minor_faults_per_call=pre['minor_faults_median']/shape[3],
   unstable=any(r['cv_total']>.1 or r['frequency_unstable'] for r in (online,workspace,pre,reserved,best)))
  out.append(row)
 return out

def effects(cells):
 sr=cells['same','rolling']['calls_median_ns'];st=cells['same','retained']['calls_median_ns']
 dr=cells['distinct','rolling']['calls_median_ns'];dt=cells['distinct','retained']['calls_median_ns']
 return dict(query_effect_rolling=dr/sr,query_effect_retained=dt/st,output_effect_same=st/sr,output_effect_distinct=dt/dr,
  interaction_ratio=dt*sr/(dr*st),four_cell_range=max(sr,st,dr,dt)/min(sr,st,dr,dt),
  unstable=any(c['cv_calls']>.1 or c['frequency_unstable'] for c in cells.values()))

def factorial(rows):
 groups=collections.defaultdict(dict)
 for r in rows:groups[r['dim'],r['nq'],r['nb'],r['reuse'],r['method']][r['query_mode'],r['output_mode']]=r
 out=[]
 for key,cells in sorted(groups.items()):
  row=dict(zip(('dim','nq','nb','reuse','method'),key));row.update(effects(cells));out.append(row)
 return out

def write_csv(path,rows):
 with path.open('x',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def main():
 p=argparse.ArgumentParser();p.add_argument('--alloc',type=pathlib.Path,required=True);p.add_argument('--workset',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
 am,ar=load(a.alloc);wm,wr=load(a.workset)
 if am['experiment']!='alloc' or wm['experiment']!='workset' or am['binary_sha256']!=wm['binary_sha256']:raise ValueError('matched binary/experiment required')
 ac=allocation(ar);wf=factorial(wr);a.output.mkdir(parents=True,exist_ok=False)
 for name,rows in [('alloc-groups.csv',ar),('alloc-comparisons.csv',ac),('workset-groups.csv',wr),('workset-effects.csv',wf)]:write_csv(a.output/name,rows)
 summary=dict(source_commit=am['source_commit'],binary_sha256=am['binary_sha256'],alloc_sha256=am['samples_sha256'],workset_sha256=wm['samples_sha256'],
  raw_records=am['raw_records']+wm['raw_records'],measured_records=am['measured_records']+wm['measured_records'],
  allocation_comparisons=len(ac),allocation_unstable=sum(r['unstable'] for r in ac),factorial_comparisons=len(wf),factorial_unstable=sum(r['unstable'] for r in wf),
  r1_negative_control_max_range=max(r['four_cell_range'] for r in wf if r['reuse']==1),
  analysis_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
  caveats=['OS counts are not hardware PMU','workset time excludes observer, counters include it','online-reserved changes peak capacity','fixed-size gold-reference traversal equalized','effect ratios are descriptive, no significance claim'])
 (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
if __name__=='__main__':main()
