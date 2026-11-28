"""Strict structural/coverage validation for the frozen RQ1 experiment."""
from collections import defaultdict
BACKENDS={'scalar','rvv-ref','rvv-accum','rvv-auto','ime-online','ime-prepacked'}
def shapes(mode):
    if mode=='--slice':
        return {(d,m,n,1) for d in (128,768) for m in (1,4,16,64) for n in (32,512)} | {(128,4,33,1)}
    if mode=='--reuse':
        return {(d,m,n,r) for d,m,n in ((768,1,512),(128,64,512),(128,4,33)) for r in (1,2,4,8,16,32)}
    if mode=='--reuse-zoom':
        return {(768,1,512,r) for r in (1,2,3,4,8,16,32)}
    raise ValueError('unknown matrix mode')

def validate(records,mode):
    grouped=defaultdict(list)
    for row in records:
        if row['schema']!='rq1-v1' or row['mode']!=mode or type(row['warmup']) is not bool:
            raise ValueError('schema or mode mismatch')
        if row['correct'] is not True or row['cpu_start']!=8 or row['cpu_end']!=8:
            raise ValueError('incorrect result/domain')
        for field in ('prepare_ns','prepare_inner_ns','release_ns','calls_ns','episode_ns','pack_sum_ns','kernel_sum_ns','prepared_bytes'):
            if type(row[field]) is not int or row[field]<0: raise ValueError('invalid time/bytes')
        if row['episode_ns']<row['prepare_ns']+row['release_ns']+row['calls_ns'] or row['calls_ns']<=0:
            raise ValueError('invalid full-cost timing')
        if row['calls_ns']<row['pack_sum_ns']+row['kernel_sum_ns'] or row['prepare_inner_ns']>row['prepare_ns']:
            raise ValueError('invalid internal phase timing')
        if row['backend']=='ime-prepacked':
            expected=((row['nb']+31)//32)*32*row['dim']
            if row['prepared_bytes']!=expected: raise ValueError('packed allocation mismatch')
        elif row['prepared_bytes'] or row['prepare_ns'] or row['release_ns']:
            raise ValueError('unexpected prepack accounting')
        key=(row['dim'],row['nq'],row['nb'],row['reuse'],row['backend'])
        grouped[key].append(row)
    expected={(*s,b) for s in shapes(mode) for b in BACKENDS}
    if set(grouped)!=expected: raise ValueError('incomplete shape/backend coverage')
    checksums=defaultdict(set)
    for key,group in grouped.items():
        warm=sorted(r['repetition'] for r in group if r['warmup'])
        measured=sorted(r['repetition'] for r in group if not r['warmup'])
        if warm!=list(range(5)) or measured!=list(range(30)): raise ValueError('missing or duplicate repetition')
        for row in group: checksums[key[:4]].add(row['score_checksum'])
    if any(len(s)!=1 for s in checksums.values()): raise ValueError('cross-backend checksum mismatch')
    return grouped
