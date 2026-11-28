#!/usr/bin/env python3
"""Recreate the RQ1 crossover figure from verified processed CSVs."""
import argparse,csv,hashlib,json,pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def main():
    p=argparse.ArgumentParser();p.add_argument('processed',type=pathlib.Path);p.add_argument('output',type=pathlib.Path)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    group_path=args.processed/'reuse-groups.csv';validation_path=args.processed/'reuse-validation.csv'
    with group_path.open(newline='') as f: groups=list(csv.DictReader(f))
    with validation_path.open(newline='') as f: comparisons=list(csv.DictReader(f))
    comparisons=[r for r in comparisons if (r['dim'],r['nq'],r['nb'])==('768','1','512')]
    comparisons.sort(key=lambda r:int(r['reuse']))
    by_key={(int(r['reuse']),r['backend']):r for r in groups if (r['dim'],r['nq'],r['nb'])==('768','1','512')}
    R=[int(r['reuse']) for r in comparisons]
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    fig,(ax,bx)=plt.subplots(1,2,figsize=(11.8,4.5))
    series=[('Best tested RVV','#4b5563','s',lambda r:r['best_rvv_at_R']),
            ('IME online','#c87832','^',lambda r:'ime-online'),
            ('IME prepacked','#007c83','o',lambda r:'ime-prepacked')]
    for label,color,marker,select in series:
        rows=[by_key[(int(r['reuse']),select(r))] for r in comparisons]
        y=[float(v['episode_median_ns'])/reuse/1000 for v,reuse in zip(rows,R)]
        low=[float(v['p05_episode_ns'])/reuse/1000 for v,reuse in zip(rows,R)]
        high=[float(v['p95_episode_ns'])/reuse/1000 for v,reuse in zip(rows,R)]
        ax.plot(R,y,label=label,color=color,marker=marker,lw=1.6)
        ax.fill_between(R,low,high,color=color,alpha=.12)
    predicted=[float(r['predicted_pre_episode_ns'])/int(r['reuse'])/1000 for r in comparisons]
    ax.plot(R,predicted,'--',color='#007c83',lw=1.2,label='Prepacked model (R=1 fit)')
    ax.set_xscale('log',base=2);ax.set_xticks(R,labels=R)
    ax.set_xlabel('Database reuse count R');ax.set_ylabel('Median episode time / R (microseconds)')
    ax.set_title('Full cost includes preparation and final release',fontsize=10)
    ax.grid(axis='y',alpha=.2);ax.legend(fontsize=8,loc='upper right')
    ratios=[float(r['speedup_vs_best_tested_rvv']) for r in comparisons]
    bx.axhline(1,color='#6b7280',lw=1,ls='--')
    bx.plot(R,ratios,color='#007c83',marker='o',label='Best tested RVV / IME prepacked')
    bad=[i for i,r in enumerate(comparisons) if r['unstable']=='True' or r['fitting_unstable']=='True']
    if bad:
        bx.scatter([R[i] for i in bad],[ratios[i] for i in bad],s=110,facecolors='white',edgecolors='#c87832',lw=1.5,zorder=4,label='CV > 10% in fit or comparison')
    if 2 in R and 3 in R:
        label=f'R=2: {ratios[R.index(2)]:.2f}x\nR=3: {ratios[R.index(3)]:.2f}x'
        bx.annotate(label,xy=(3,ratios[R.index(3)]),xytext=(1.15,1.9),arrowprops={'arrowstyle':'->','color':'#4b5563'},fontsize=9)
    bx.set_xscale('log',base=2);bx.set_xticks(R,labels=R)
    bx.set_xlabel('Database reuse count R');bx.set_ylabel('Full-cost speedup (ratio of medians)')
    bx.set_title('Observed boundary under the strongest tested reference',fontsize=10)
    bx.grid(axis='y',alpha=.2);bx.legend(fontsize=8,loc='lower right')
    fig.suptitle('A100 INT8/IP: d=768, query batch=1, candidates=512',fontsize=12)
    freq=sorted({r['min_frequency_khz'] for r in groups}|{r['max_frequency_khz'] for r in groups})
    caption=f'Source: {args.processed.name} | CPU8 | observed frequency (kHz): {", ".join(freq)} | 5 warmups + 30 measured episodes per point'
    fig.text(.06,.02,caption+'\nShading: descriptive p05-p95; warm data; RVV reference is an offline minimum across three tested implementations.',fontsize=8)
    fig.tight_layout(rect=(0,.11,1,.92))
    for suffix in ('png','pdf'):fig.savefig(args.output/f'rq1-crossover.{suffix}',dpi=180)
    metadata={'matplotlib':matplotlib.__version__,'inputs':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in (group_path,validation_path)},
              'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
              'purpose':'preliminary student-paper research figure; not a system performance claim'}
    (args.output/'figure-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(json.dumps(metadata))
if __name__=='__main__':main()
