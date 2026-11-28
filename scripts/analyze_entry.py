#!/usr/bin/env python3
import argparse,collections,csv,hashlib,json,pathlib,random,statistics as stats
from entry_data import SHAPES,validate_entry,validate_guard
from summarize_matrix import summarize
from analyze_m1m4 import percentile

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def check_rounds(manifests):
    if len(manifests)!=2 or {m['round'] for m in manifests}!={1,2}:raise ValueError('one forward and one reversed round required')
    if any((m['timing_records'],m['pmu_records'],m['measured_records'])!=(2940,80,2580) for m in manifests):raise ValueError('per-round count mismatch')
def independent_ratio(a,b,resamples=2000):
    if len(a)<2 or len(b)<2 or min(a)<=0 or min(b)<=0:raise ValueError('positive independent samples required')
    ratio=stats.median(a)/stats.median(b);rng=random.Random(20260906)
    boot=[stats.median(rng.choices(a,k=len(a)))/stats.median(rng.choices(b,k=len(b))) for _ in range(resamples)]
    return ratio,percentile(boot,.025),percentile(boot,.975)

def profile_summary(rows):
    good=[r for r in rows if r['running_ns']/r['enabled_ns']>=.99]
    times=[r['total_ns']/r['loops'] for r in rows]
    result=dict(count=len(rows),eligible=len(good),excluded=len(rows)-len(good),time_per_validate_ns=stats.median(times),cv_time=stats.stdev(times)/stats.mean(times),min_running_fraction=min(r['running_ns']/r['enabled_ns'] for r in rows))
    for name in ('cycles','instructions','branches','branch_misses'):
        result[name+'_per_validate']=stats.median(r[name]/r['loops'] for r in good) if good else None
    return result

def read_json(path):return json.loads(path.read_text())
def read_rows(path):return [json.loads(x) for x in path.read_text().splitlines()]
def load(path):
    meta=read_json(path/'run-manifest.json')
    if meta['status']!='validated':raise ValueError('incomplete run')
    identities=meta['builds']
    for guard in ('scan','word'):
        for file,key in (('compile_commands.json','compile_commands_sha256'),('CMakeCache.txt','cache_sha256')):
            if sha(path/(guard+'-'+file))!=identities[guard][key]:raise ValueError('build manifest hash')
    a,b=(identities[g]['object_sha256'] for g in ('scan','word'))
    if len(a)!=10 or set(a)!=set(b) or any(a[k]!=b[k] for k in a if k!='capability.cpp.o'):raise ValueError('unmatched numerical objects')
    data={};boundaries=[];groups=[];raw_count=0
    for job in meta['jobs']:
        folder=path/job['key']
        for file,key in (('samples.jsonl','samples_sha256'),('boundary.json','boundary_sha256')):
            if sha(folder/file)!=job[key]:raise ValueError('job hash')
        rows=read_rows(folder/'samples.jsonl');env=read_json(folder/'boundary.json')
        raw_count+=len(rows)
        if len(rows)!=job['records']:raise ValueError('job count mismatch')
        grouped=validate_entry(rows,env,job['shape'],5,30,job['guard'],job['observer'])
        if any(r['kernel_commit']!=meta['source_commit'] or r['run_id']!=meta['run_id'] for r in rows):raise ValueError('sample provenance')
        shape=tuple(job['shape']);prefix=(*shape,job['guard'],job['observer'])
        if prefix in data:raise ValueError('duplicate job')
        data[prefix]={m:[r for r in g if not r['warmup']] for m,g in grouped.items()}
        for method,values in data[prefix].items():groups.append(dict(run_id=meta['run_id'],guard=job['guard'],observer=job['observer'],**summarize(values)))
        temps=[z['temperature_millic'] for s in ('before','after') for z in env[s]['thermal_zones'] if z['temperature_millic'] is not None]
        boundaries.append(dict(run_id=meta['run_id'],dim=shape[0],nq=shape[1],nb=shape[2],guard=job['guard'],observer=job['observer'],
                               loop_wall_ns=env['loop_wall_ns'],loop_observation_ns=env['loop_observation_ns'],observation_fraction=env['loop_observation_ns']/env['loop_wall_ns'],max_boundary_temperature_millic=max(temps,default=None)))
    if set(data)!={(*s,g,o) for s in SHAPES for g in ('scan','word') for o in ('sample','shape')}:raise ValueError('factorial coverage')
    effects=[]
    for shape in SHAPES:
        for method in next(iter(data.values())):
            cells={(g,o):data[(*shape,g,o)][method] for g in ('scan','word') for o in ('sample','shape')}
            for name,num,den in [('guard_sample',('scan','sample'),('word','sample')),('guard_shape',('scan','shape'),('word','shape')),
                                 ('observer_scan',('scan','sample'),('scan','shape')),('observer_word',('word','sample'),('word','shape'))]:
                a,b=cells[num],cells[den];ratio,lo,hi=independent_ratio([r['total_ns'] for r in a],[r['total_ns'] for r in b])
                effects.append(dict(run_id=meta['run_id'],dim=shape[0],nq=shape[1],nb=shape[2],method=method,contrast=name,ratio=ratio,ci025=lo,ci975=hi,
                                    unstable=summarize(a)['unstable'] or summarize(b)['unstable']))
    if raw_count!=meta['timing_records']:raise ValueError('timing count mismatch')
    pmu={};pmu_groups=[];pmu_effects=[];profile_count=0
    for job in meta['profiles']:
        file=path/job['key']/'samples.jsonl'
        if sha(file)!=job['samples_sha256']:raise ValueError('PMU hash')
        profile_rows=read_rows(file);profile_count+=len(profile_rows)
        if len(profile_rows)!=job['records']:raise ValueError('profile count mismatch')
        groups0=validate_guard(profile_rows,job['guard'])
        for method,rows in groups0.items():
            values=[r for r in rows if not r['warmup']];pmu[job['guard'],method]=values
            pmu_groups.append(dict(run_id=meta['run_id'],guard=job['guard'],method=method,**profile_summary(values)))
    if len(pmu)!=4 or profile_count!=meta['pmu_records']:raise ValueError('PMU groups/count')
    for method in ('scalar-validate','rvv-validate'):
        for metric in ('total_ns','cycles','instructions','branches'):
            a,b=(pmu[g,method] for g in ('scan','word'))
            if metric!='total_ns':
                a=[r for r in a if r['running_ns']/r['enabled_ns']>=.99];b=[r for r in b if r['running_ns']/r['enabled_ns']>=.99]
            ratio,lo,hi=independent_ratio([r[metric]/r['loops'] for r in a],[r[metric]/r['loops'] for r in b]) if len(a)>=2 and len(b)>=2 else (None,None,None)
            pmu_effects.append(dict(run_id=meta['run_id'],method=method,metric=metric,scan_count=len(a),word_count=len(b),scan_over_word=ratio,ci025=lo,ci975=hi))
    return meta,groups,effects,boundaries,pmu_groups,pmu_effects

def write_csv(path,rows):
    with path.open('x',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main():
    p=argparse.ArgumentParser();p.add_argument('--runs',nargs='+',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    manifests=[];outputs=[[] for _ in range(5)]
    for path in a.runs:
        m,*values=load(path);manifests.append(m)
        for out,items in zip(outputs,values):out.extend(items)
    check_rounds(manifests)
    if len({m['source_commit'] for m in manifests})!=1 or len({json.dumps(m['builds'],sort_keys=True) for m in manifests})!=1:raise ValueError('matched runtime builds required')
    if len({m['run_id'] for m in manifests})!=len(manifests):raise ValueError('duplicate run')
    a.output.mkdir(parents=True,exist_ok=False)
    for name,rows in zip(('groups.csv','effects.csv','observers.csv','pmu-groups.csv','pmu-effects.csv'),outputs):write_csv(a.output/name,rows)
    summary=dict(source_commit=manifests[0]['source_commit'],raw_records=sum(m['timing_records']+m['pmu_records'] for m in manifests),
                 measured_records=sum(m['measured_records'] for m in manifests),timing_groups=len(outputs[0]),unstable_timing_groups=sum(r['unstable'] for r in outputs[0]),
                 pmu_measured=sum(r['count'] for r in outputs[3]),pmu_ineligible=sum(r['excluded'] for r in outputs[3]),analysis_sha256=sha(pathlib.Path(__file__)),
                 caveats=['independent 2000-resample95% bootstrap; no multiplicity correction','shape-mode temperatures are boundary-only, not missing sensor errors','poison/check/printing remain per-call','PMU is fullvalidate+loop, not puremask ormatrixcompute','do not pool oldpilot orolderbinaries'])
    (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');(a.output/'input-manifests.json').write_text(json.dumps(manifests,indent=2)+'\n');print(json.dumps(summary))
if __name__=='__main__':main()
