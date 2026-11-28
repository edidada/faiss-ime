#!/usr/bin/env python3
"""Paper-ready pilot comparison with scopes and losing/unstable points visible."""
import argparse
import csv
import hashlib
import json
import pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    parser=argparse.ArgumentParser();parser.add_argument('analysis',type=pathlib.Path);parser.add_argument('output',type=pathlib.Path)
    args=parser.parse_args()
    with (args.analysis/'contrasts.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
    runs=sorted({r['run_id'] for r in rows})
    if len(runs)!=2:raise ValueError('two independent pilot rounds required')
    args.output.mkdir(parents=True,exist_ok=False)
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    fig,axes=plt.subplots(2,3,figsize=(12,7.8),sharex=True,sharey=True)
    colors=['#555555','#007c83','#b7682b']
    labels=['N=32','N=512','N=8192']
    for row_index,contrast in enumerate(('best_baseline_over_lifecycle','best_baseline_over_prepacked')):
        for col,d in enumerate((32,128,768)):
            ax=axes[row_index,col]
            for run,style in zip(runs,('-','--')):
                for n,color,label in zip((32,512,8192),colors,labels):
                    cells=[r for r in rows if r['run_id']==run and int(r['dim'])==d and int(r['nb'])==n and r['contrast']==contrast]
                    cells.sort(key=lambda r:int(r['nq']))
                    if len(cells)!=4:raise ValueError('incomplete plotting slice')
                    x=[int(r['nq']) for r in cells];y=[float(r['ratio']) for r in cells]
                    ax.plot(x,y,style,color=color,lw=1,marker='o',ms=4,mfc=color if run==runs[0] else 'white',label=label if run==runs[0] else None)
                    for xx,yy,r in zip(x,y,cells):
                        lo,hi=float(r['ci025']),float(r['ci975'])
                        if not 0<lo<=hi:raise ValueError('invalid ratio interval')
                        ax.vlines(xx,lo,hi,color=color,lw=.7)
                        ax.hlines([lo,hi],xx/1.055,xx*1.055,color=color,lw=.7)
                        if r['unstable']=='True':ax.plot(xx,yy,'x',color='black',ms=7)
            ax.axhline(1,color='#777777',ls=':',lw=1);ax.set_xscale('log',base=4);ax.set_yscale('log',base=2)
            ax.set_xticks([1,4,16,64],labels=[1,4,16,64]);ax.grid(axis='y',alpha=.2)
            ax.set_title(f'd={d}: '+('prepare + call + release' if row_index==0 else 'prepared steady call'))
            if row_index==1:ax.set_xlabel('Query count M')
            if col==0:ax.set_ylabel('Fastest tested baseline / IME time')
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='upper center',bbox_to_anchor=(.5,.944),ncol=3,frameon=False,fontsize=9)
    fig.suptitle('K3 A100 CPU INT8/IP pilot: full-cost and steady boundaries',fontsize=13)
    fig.text(.05,.025,'Source: pilot36-20260905 r1/r2, 36 shapes per run; CPU8, one thread. Filled/solid=r1; open/dashed=r2.\nBaseline=min(scalar and three tested RVV references) per shape/run; not an optimal-implementation claim.\n30 measured calls after 5 warmups. Black x: compared group CV>10%; all points retained.\nRatios of medians; exploratory paired 95% intervals (2,000 resamples), not multiplicity-adjusted.\nTop charges DB preparation + call + release; bottom excludes one-time DB preparation. Instrumented, reused inputs; not saturated throughput.\nCommon prepared-reference buffer remains allocated across methods. No cold-cache, recall or Faiss end-to-end claim.',fontsize=8)
    fig.tight_layout(rect=(0,.16,1,.96))
    for ext in ('png','pdf'):fig.savefig(args.output/f'pilot36-boundaries.{ext}',dpi=180)
    meta=dict(matplotlib=matplotlib.__version__,input_sha256=hashlib.sha256((args.analysis/'contrasts.csv').read_bytes()).hexdigest(),script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),runs=runs)
    (args.output/'figure-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps(meta))


if __name__=='__main__':main()
