from collections import defaultdict
METHODS={'rvv-ref','rvv-accum','rvv-auto','m1-only','m1-pack-control','m4-tail'}

def pmu_quality(rows):
 """Retain raw samples but never silently compare incomplete unscaled counts."""
 return [dict(dim=r['dim'],nq=r['nq'],nb=r['nb'],method=r['method'],repetition=r['repetition'],
              running_fraction=r['time_running_ns']/r['time_enabled_ns'],
              eligible_unscaled_comparison=r['time_running_ns']/r['time_enabled_ns']>=0.99)
         for r in rows if r['pmu_measured']]
def shapes(mode):
 if mode=='--pmu':return {(128,4,32),(128,5,33),(768,16,512)}
 if mode!='--matrix':raise ValueError('unknown mode')
 return {(d,m,n) for d in (128,768) for m in (1,3,4,5,7,8,9,15,16,17,64) for n in (31,32,33)} | {(d,m,512) for d in (128,768) for m in (1,4,16,64)} | {(d,m,n) for d in (128,768) for m,n in ((1,128),(4,32),(16,8),(32,4))}
def validate(rows,mode):
 groups=defaultdict(list);checksums=defaultdict(set)
 for row in rows:
  if row['schema']!='m1m4-v1' or row['mode']!=mode or type(row['warmup']) is not bool:raise ValueError('schema/mode')
  if row['correct'] is not True or row['score_checksum']!=row['expected_checksum'] or row['cpu_start']!=8 or row['cpu_end']!=8:raise ValueError('correctness/domain')
  for field in ('total_ns','pack_ns','kernel_ns','db_prepare_ns_once','db_prepared_bytes','base_requested_bytes_estimate_per_call','time_enabled_ns','time_running_ns','cycles_raw','instructions_raw','branches_raw','branch_misses_raw'):
   if type(row[field]) is not int or row[field]<0:raise ValueError('invalid measurement')
  if row['total_ns']<=0 or row['total_ns']<row['pack_ns']+row['kernel_ns']:raise ValueError('phase timing')
  d,m,n,method=row['dim'],row['nq'],row['nb'],row['method'];padded=((n+31)//32)*32
  if row['db_prepared_bytes']!=padded*d or row['padded_candidates']!=padded:raise ValueError('layout')
  m4=m//4 if method=='m4-tail' else 0;m1=m%4 if method=='m4-tail' else m if method.startswith('m1-') else 0
  if row['m1_calls_per_tile']!=m1 or row['m4_calls_per_tile']!=m4:raise ValueError('schedule count')
  if row['base_requested_bytes_estimate_per_call']!=(m1+m4)*padded*d:raise ValueError('load estimate')
  loops=(256 if n>=512 else 2048) if mode=='--pmu' else 1
  if row['loops']!=loops:raise ValueError('profile loop count')
  measured=mode=='--pmu' and not row['warmup']
  if row['pmu_measured']!=measured:raise ValueError('PMU scope')
  if measured and (row['cycles_raw']<=0 or row['instructions_raw']<=0 or not 0<row['time_running_ns']<=row['time_enabled_ns']):raise ValueError('PMU unavailable/count error')
  if not measured and any(row[k]!=0 for k in ('time_enabled_ns','time_running_ns','cycles_raw','instructions_raw','branches_raw','branch_misses_raw')):raise ValueError('counter outside measured scope')
  groups[d,m,n,method].append(row);checksums[d,m,n].add(row['score_checksum'])
 if set(groups)!={(*s,method) for s in shapes(mode) for method in METHODS}:raise ValueError('matrix coverage')
 for group in groups.values():
  for warm,count in ((True,5),(False,5 if mode=='--pmu' else 30)):
   if sorted(row['repetition'] for row in group if row['warmup']==warm)!=list(range(count)):raise ValueError('missing/duplicate repetition')
 if any(len(h)!=1 for h in checksums.values()):raise ValueError('cross-method checksum')
 return groups
