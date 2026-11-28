from collections import defaultdict
SHAPES={(768,1,512),(128,64,512),(128,4,33)}
METHODS={'rvv-ref','rvv-accum','rvv-auto','ime-online','ime-workspace','ime-prepacked','ime-online-reserved'}
def expected_keys(experiment):
 if experiment=='alloc':return {(*s,r,b,'distinct','retained') for s in SHAPES for r in (1,4,16) for b in METHODS}
 if experiment=='workset':return {(*s,r,b,q,o) for s in SHAPES for r in (1,4,16,32) for b in ('rvv-ref','rvv-accum','rvv-auto','ime-prepacked') for q in ('same','distinct') for o in ('rolling','retained')}
 raise ValueError('unknown experiment')
def validate(rows,experiment):
 groups=defaultdict(list);checksums=defaultdict(set)
 for row in rows:
  if row['schema']!='ablation-v1' or row['experiment']!=experiment or type(row['warmup']) is not bool:raise ValueError('schema/experiment mismatch')
  if row['correct'] is not True or row['cpu_start']!=8 or row['cpu_end']!=8:raise ValueError('incorrect result/domain')
  fields=('setup_ns','release_ns','calls_ns','total_ns','wall_episode_ns','pack_ns','kernel_ns','extra_db_bytes','minor_faults','major_faults','voluntary_switches','involuntary_switches')
  if any(type(row[f]) is not int or row[f]<0 for f in fields):raise ValueError('invalid measurement')
  if row['calls_ns']<=0 or row['calls_ns']<row['pack_ns']+row['kernel_ns']:raise ValueError('invalid phase sum')
  total=row['setup_ns']+row['calls_ns']+row['release_ns']
  if row['total_ns']<total or row['wall_episode_ns']<row['total_ns']:raise ValueError('invalid full cost')
  if experiment=='workset' and row['total_ns']!=total:raise ValueError('workset must exclude observer time')
  if experiment=='alloc' and row['total_ns']!=row['wall_episode_ns']:raise ValueError('allocation must count full episode')
  d,m,n,r=row['dim'],row['nq'],row['nb'],row['reuse']
  db_bytes=((n+31)//32)*32*d if row['method'] in ('ime-workspace','ime-prepacked','ime-online-reserved') else 0
  if row['extra_db_bytes']!=db_bytes:raise ValueError('extra DB bytes')
  transient=((n+31)//32)*32*d if row['method'] in ('ime-online','ime-online-reserved') else 0
  if row['transient_db_peak_bytes']!=transient or row['db_buffer_peak_bytes']!=db_bytes+transient:raise ValueError('DB peak accounting')
  if not db_bytes and (row['setup_ns'] or row['release_ns']):raise ValueError('unexpected setup/release')
  if row['active_query_bytes']!=(r if row['query_mode']=='distinct' else 1)*m*d:raise ValueError('query footprint')
  if row['active_output_bytes']!=(r if row['output_mode']=='retained' else 1)*m*n*4:raise ValueError('output footprint')
  maximum=16 if experiment=='alloc' else 32
  if row['query_capacity_bytes']!=maximum*m*d or row['output_capacity_bytes']!=maximum*m*n*4:raise ValueError('unequal buffer capacity')
  if row['reference_capacity_bytes']!=maximum*m*n*4 or row['active_reference_bytes']!=(r*m*n*4 if experiment=='workset' else 0):raise ValueError('unequal reference footprint')
  key=(d,m,n,r,row['method'],row['query_mode'],row['output_mode']);groups[key].append(row)
  checksums[d,m,n,r,row['query_mode']].add(row['score_checksum'])
 if set(groups)!=expected_keys(experiment):raise ValueError('matrix coverage')
 for group in groups.values():
  for warm,count in ((True,5),(False,30)):
   if sorted(row['repetition'] for row in group if row['warmup']==warm)!=list(range(count)):raise ValueError('missing/duplicate repetition')
 if any(len(h)!=1 for h in checksums.values()):raise ValueError('cross-method/output checksum')
 return groups
