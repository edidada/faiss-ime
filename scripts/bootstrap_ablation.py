#!/usr/bin/env python3
"""Exploratory paired bootstrap within each 30-repeat block, not a population CI."""
import argparse,csv,hashlib,json,pathlib,random,statistics
from ablation_data import validate
def quantile(values,q):
 values=sorted(values);position=(len(values)-1)*q;lo=int(position);hi=min(lo+1,len(values)-1)
 return values[lo]+(values[hi]-values[lo])*(position-lo)
def interval(numerator,denominator,seed=20260907,draws=2000):
 if len(numerator)!=len(denominator) or not numerator or min(denominator)<=0:raise ValueError('bad paired data')
 rng=random.Random(seed);estimates=[];n=len(numerator)
 for _ in range(draws):
  indices=[rng.randrange(n) for _ in range(n)]
  estimates.append(statistics.median(numerator[i] for i in indices)/statistics.median(denominator[i] for i in indices))
 return statistics.median(numerator)/statistics.median(denominator),quantile(estimates,.025),quantile(estimates,.975)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runs',type=pathlib.Path,nargs='+',required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
 output=[];inputs=[]
 for run in a.runs:
  manifest=json.loads((run/'run-manifest.json').read_text());payload=(run/'samples.jsonl').read_bytes()
  if hashlib.sha256(payload).hexdigest()!=manifest['samples_sha256']:raise ValueError('hash mismatch')
  grouped=validate([json.loads(x) for x in payload.splitlines()],manifest['experiment'])
  inputs.append(dict(run_id=manifest['run_id'],sha256=manifest['samples_sha256']))
  if manifest['experiment']=='alloc':
   contrasts=[(d,m,n,R,label,(num,'distinct','retained'),(den,'distinct','retained'),'total_ns') for d,m,n in ((768,1,512),(128,64,512),(128,4,33)) for R in (1,4,16)
    for label,num,den in (('online_over_workspace','ime-online','ime-workspace'),('workspace_over_prepacked','ime-workspace','ime-prepacked'),('reserved_over_online','ime-online-reserved','ime-online'))]
  else:
   contrasts=[(128,64,512,R,'output_effect_'+q,('ime-prepacked',q,'retained'),('ime-prepacked',q,'rolling'),'calls_ns') for R in (1,4,16,32) for q in ('same','distinct')]
  for d,m,n,R,label,num,den,field in contrasts:
   def values(key):return [r[field] for r in sorted(grouped[d,m,n,R,*key],key=lambda x:x['repetition']) if not r['warmup']]
   ratio,lo,hi=interval(values(num),values(den))
   output.append(dict(run_id=manifest['run_id'],dim=d,nq=m,nb=n,reuse=R,contrast=label,metric=field,ratio=ratio,ci025=lo,ci975=hi))
 a.output.mkdir(parents=True,exist_ok=False)
 with (a.output/'paired-intervals.csv').open('x',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(output[0]));writer.writeheader();writer.writerows(output)
 metadata=dict(inputs=inputs,seed=20260907,draws=2000,method='paired resampling of repetition blocks, ratio of medians',
  scope='exploratory within-run percentile intervals; no multiplicity adjustment; no population/significance guarantee',script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest())
 (a.output/'bootstrap-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n');print(json.dumps({'contrasts':len(output)}))
if __name__=='__main__':main()
