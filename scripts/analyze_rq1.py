#!/usr/bin/env python3
"""Full-cost RQ1 comparisons and out-of-run repeated-use model validation."""
import argparse,collections,csv,hashlib,json,math,pathlib,statistics
from rq1_data import validate

def threshold(fixed_pre,steady_pre,fixed_rvv,steady_rvv):
    delta=steady_rvv-steady_pre
    fixed=fixed_pre-fixed_rvv
    if delta<=0: return None
    return max(1,math.floor(fixed/delta)+1)

def quantile(values,q):
    ordered=sorted(values);pos=(len(ordered)-1)*q;lo=int(pos);hi=min(lo+1,len(ordered)-1)
    return ordered[lo]+(ordered[hi]-ordered[lo])*(pos-lo)

def summarize(records,mode):
    groups=validate(records,mode);out=[]
    for key,group in sorted(groups.items()):
        measured=[r for r in group if not r['warmup']]
        median=lambda field:statistics.median(r[field] for r in measured)
        times=[r['episode_ns'] for r in measured];cv=statistics.stdev(times)/statistics.mean(times)
        freq={r[k] for r in measured for k in ('frequency_before_khz','frequency_after_khz')}
        out.append(dict(dim=key[0],nq=key[1],nb=key[2],reuse=key[3],backend=key[4],count=len(measured),
          episode_median_ns=median('episode_ns'),calls_median_ns=median('calls_ns'),
          fixed_median_ns=statistics.median(r['episode_ns']-r['calls_ns'] for r in measured),
          prepare_median_ns=median('prepare_ns'),release_median_ns=median('release_ns'),
          pack_median_ns=median('pack_sum_ns'),kernel_median_ns=median('kernel_sum_ns'),
          p05_episode_ns=quantile(times,.05),p95_episode_ns=quantile(times,.95),
          prepared_bytes=measured[0]['prepared_bytes'],cv=cv,unstable=cv>.1 or len(freq)!=1 or min(freq)<0,
          min_frequency_khz=min(freq),max_frequency_khz=max(freq)))
    return out

def load_run(path):
    payload=(path/'samples.jsonl').read_bytes();manifest=json.loads((path/'run-manifest.json').read_text())
    if hashlib.sha256(payload).hexdigest()!=manifest['samples_sha256']: raise ValueError('raw SHA mismatch')
    records=[json.loads(line) for line in payload.splitlines()]
    if len(records)!=manifest['raw_records']: raise ValueError('raw count mismatch')
    return manifest,summarize(records,manifest['mode'])

def shape_groups(rows):
    groups=collections.defaultdict(dict)
    for r in rows:groups[r['dim'],r['nq'],r['nb'],r['reuse']][r['backend']]=r
    return groups

def best_rvv(group):
    return min((group[b] for b in ('rvv-ref','rvv-accum','rvv-auto')),key=lambda r:r['episode_median_ns'])

def compare_slice(rows):
    out=[]
    for shape,g in sorted(shape_groups(rows).items()):
        ref=best_rvv(g);pre=g['ime-prepacked'];online=g['ime-online'];old=g['rvv-ref']
        out.append(dict(dim=shape[0],nq=shape[1],nb=shape[2],rvv_reference=ref['backend'],
          strengthened_rvv_ratio=old['episode_median_ns']/ref['episode_median_ns'],
          online_speedup=ref['episode_median_ns']/online['episode_median_ns'],
          prepacked_first_use_speedup=ref['episode_median_ns']/pre['episode_median_ns'],
          prepacked_steady_speedup=ref['calls_median_ns']/pre['calls_median_ns'],
          predicted_first_win_R=threshold(pre['fixed_median_ns'],pre['calls_median_ns'],ref['fixed_median_ns'],ref['calls_median_ns']),
          fixed_pre_ns=pre['fixed_median_ns'],steady_pre_ns=pre['calls_median_ns'],
          fixed_rvv_ns=ref['fixed_median_ns'],steady_rvv_ns=ref['calls_median_ns'],
          reference_unstable=ref['unstable'],online_unstable=online['unstable'],prepacked_unstable=pre['unstable'],
          prepared_bytes=pre['prepared_bytes']))
    return out

def validate_predictions(slice_rows,reuse_rows):
    fitted={(r['dim'],r['nq'],r['nb']):r for r in compare_slice(slice_rows)};out=[]
    for shape,g in sorted(shape_groups(reuse_rows).items()):
        model=fitted[shape[:3]];R=shape[3];pre=g['ime-prepacked'];ref=g[model['rvv_reference']];best=best_rvv(g)
        prediction=model['fixed_pre_ns']+R*model['steady_pre_ns']
        out.append(dict(dim=shape[0],nq=shape[1],nb=shape[2],reuse=R,fitted_rvv=model['rvv_reference'],
          predicted_first_win_R=model['predicted_first_win_R'],
          observed_pre_episode_ns=pre['episode_median_ns'],predicted_pre_episode_ns=prediction,
          pre_prediction_relative_error=(prediction-pre['episode_median_ns'])/pre['episode_median_ns'],
          speedup_vs_fixed_rvv=ref['episode_median_ns']/pre['episode_median_ns'],
          best_rvv_at_R=best['backend'],speedup_vs_best_tested_rvv=best['episode_median_ns']/pre['episode_median_ns'],
          online_speedup_vs_best_tested_rvv=best['episode_median_ns']/g['ime-online']['episode_median_ns'],
          unstable=pre['unstable'] or ref['unstable'] or best['unstable'],
          fitting_unstable=model['reference_unstable'] or model['prepacked_unstable']))
    return out

def write_csv(path,rows):
    with path.open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slice',type=pathlib.Path,required=True)
    parser.add_argument('--reuse',type=pathlib.Path)
    parser.add_argument('--output',type=pathlib.Path,required=True)
    args=parser.parse_args();manifest,rows=load_run(args.slice)
    if manifest['mode']!='--slice':raise ValueError('fitting requires slice data')
    comparisons=compare_slice(rows)
    args.output.mkdir(parents=True,exist_ok=False)
    write_csv(args.output/'slice-groups.csv',rows);write_csv(args.output/'slice-comparisons.csv',comparisons)
    summary={'slice_source_commit':manifest['source_commit'],'slice_raw_sha256':manifest['samples_sha256'],
      'slice_raw_records':manifest['raw_records'],'slice_groups':len(rows),'slice_unstable_groups':sum(r['unstable'] for r in rows),
      'shapes':len(comparisons),'rvv_choices':dict(collections.Counter(r['rvv_reference'] for r in comparisons)),
      'online_wins_all':sum(r['online_speedup']>1 for r in comparisons),
      'prepacked_steady_wins_all':sum(r['prepacked_steady_speedup']>1 for r in comparisons),
      'model':'episode_pre(R)=fixed_pre+R*steady_pre; fixed_pre includes prepare+release+wrapper; strict wins only',
      'reference':'best median of three measured RVV versions, offline bound; model reference fixed using slice',
      'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
      'caveats':['warm repeated data','no optimal-RVV claim','no Faiss/FP32/system claim','CV>10% and frequency drift flagged, no sample deletion']}
    if args.reuse:
        reuse_manifest,reuse_rows=load_run(args.reuse)
        if reuse_manifest['mode'] not in ('--reuse','--reuse-zoom'):raise ValueError('validation requires reuse episodes')
        if reuse_manifest['binary_sha256']!=manifest['binary_sha256']:raise ValueError('binary changed across fit and validation')
        validation=validate_predictions(rows,reuse_rows)
        write_csv(args.output/'reuse-groups.csv',reuse_rows);write_csv(args.output/'reuse-validation.csv',validation)
        stable=[r for r in validation if not r['unstable'] and not r['fitting_unstable']]
        summary.update(reuse_raw_records=reuse_manifest['raw_records'],reuse_raw_sha256=reuse_manifest['samples_sha256'],
          reuse_unstable_groups=sum(r['unstable'] for r in reuse_rows),validation_points=len(validation),stable_validation_points=len(stable),
          median_abs_prediction_error_stable=statistics.median(abs(r['pre_prediction_relative_error']) for r in stable) if stable else None)
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))

if __name__=='__main__':main()
