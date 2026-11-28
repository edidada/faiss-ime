#!/usr/bin/env python3
import argparse,csv,hashlib,json,pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

def rows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))
def main():
    p=argparse.ArgumentParser();p.add_argument('analysis',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
    groups=rows(a.analysis/'groups.csv');effects=rows(a.analysis/'effects.csv');pg=rows(a.analysis/'pmu-groups.csv');pe=rows(a.analysis/'pmu-effects.csv')
    runs=sorted({r['run_id'] for r in groups})
    if len(runs)!=2:raise ValueError('two rounds required')
    a.output.mkdir(parents=True,exist_ok=False)
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
    fig,axes=plt.subplots(2,2,figsize=(12,8.5));colors={'scan':'#777777','word':'#007c83'}
    for ri,run in enumerate(runs):
        for guard,offset in [('scan',-.12),('word',.12)]:
            for i,method in enumerate(('scalar-validate','rvv-validate')):
                r=next(r for r in pg if r['run_id']==run and r['guard']==guard and r['method']==method)
                axes[0,0].plot(i+offset+ri*.025,float(r['time_per_validate_ns'])/1000,'o',color=colors[guard],mfc=colors[guard] if ri==0 else 'white')
        for i,metric in enumerate(('instructions','branches')):
            r=next(r for r in pe if r['run_id']==run and r['method']=='rvv-validate' and r['metric']==metric)
            if not r['scan_over_word']:continue
            x=i+ri*.07;v=1/float(r['scan_over_word']);lo=1/float(r['ci975']);hi=1/float(r['ci025'])
            axes[0,1].plot(x,v,'o',color=colors['word'],mfc=colors['word'] if ri==0 else 'white')
            axes[0,1].vlines(x,lo,hi,color=colors['word']);axes[0,1].hlines([lo,hi],x-.035,x+.035,color=colors['word'])
        methods=('scalar','rvv-ref','rvv-accum','rvv-auto','ime-online','ime-prepacked','ime-lifecycle')
        for guard,offset in [('scan',-.12),('word',.12)]:
            values=[]
            for i,method in enumerate(methods):
                r=next(r for r in groups if r['run_id']==run and r['guard']==guard and r['observer']=='shape' and (r['dim'],r['nq'],r['nb'])==('32','1','32') and r['backend']==method)
                v=float(r['total_median_ns'])/1000;values.append(v)
                axes[1,0].plot(i+offset+ri*.025,v,'o',color=colors[guard],mfc=colors[guard] if ri==0 else 'white',ms=4)
                if r['unstable']=='True':axes[1,0].plot(i+offset+ri*.025,v,'x',color='black',ms=7)
            axes[1,0].plot([i+offset+ri*.025 for i in range(len(methods))],values,'-' if ri==0 else '--',color=colors[guard],lw=.7,alpha=.6)
        shapes=[('32','1','32'),('32','64','8192'),('768','16','8192')]
        for guard,offset in [('scan',-.1),('word',.1)]:
            for i,shape in enumerate(shapes):
                r=next(r for r in effects if r['run_id']==run and (r['dim'],r['nq'],r['nb'])==shape and r['method']=='ime-prepacked' and r['contrast']=='observer_'+guard)
                x=i+offset+ri*.02;v=float(r['ratio']);lo=float(r['ci025']);hi=float(r['ci975'])
                axes[1,1].plot(x,v,'o',color=colors[guard],mfc=colors[guard] if ri==0 else 'white',ms=4)
                axes[1,1].vlines(x,lo,hi,color=colors[guard],lw=.7);axes[1,1].hlines([lo,hi],x-.03,x+.03,color=colors[guard],lw=.7)
                if r['unstable']=='True':axes[1,1].plot(x,v,'x',color='black',ms=7)
    axes[0,0].set_xticks([0,1],labels=['Scalar configuration','RVV configuration']);axes[0,0].set_ylabel('Full validate() time per call (us)');axes[0,0].set_title('Isolated validation: scalar negative control')
    axes[0,1].set_xticks([0,1],labels=['Instructions','Branches']);axes[0,1].set_ylabel('Word / scan count per validate()');axes[0,1].axhline(1,color='#555555',ls=':',lw=1);axes[0,1].set_ylim(bottom=0);axes[0,1].set_title('PMU: validation work, not matrix computation')
    axes[1,0].set_xticks(range(7),labels=['Scalar','RVV-ref','RVV-acc','RVV-auto','IME-online','IME-steady','IME-life'],rotation=25,ha='right');axes[1,0].set_ylabel('Median complete API time (us)');axes[1,0].set_title('d=32, M=1, N=32; shape-boundary thermal observation')
    axes[1,1].set_xticks(range(3),labels=['32 / 1 / 32','32 / 64 / 8192','768 / 16 / 8192']);axes[1,1].set_xlabel('Shape d / M / N');axes[1,1].set_ylabel('Per-sample / shape-observed call time');axes[1,1].axhline(1,color='#555555',ls=':',lw=1);axes[1,1].set_title('Observer sensitivity: IME prepared steady call')
    for ax in axes.flat:ax.grid(axis='y',alpha=.2)
    fig.legend([Line2D([0],[0],marker='o',color=c) for c in colors.values()],['Original scan','Equivalent word-mask'],loc='upper center',bbox_to_anchor=(.5,.949),ncol=2,frameon=False)
    fig.suptitle('K3 A100 CPU: safe entry-cost optimization and observation controls',fontsize=13)
    fig.text(.05,.022,'Source: entry-observer-20260905 r1/r2, CPU8, same frozen runtime source; filled=r1, open=r2.\nTop: 15 measured profiles after 5 warmups, 4,096 validate() calls/profile; unscaled PMU excludes running fractions below99%.\nBottom: 30 calls after 5 warmups. Cross-condition intervals: independent bootstrap, 2,000 resamples, 95%, no multiplicity correction.\nBlack x marks a compared total-time CV>10%. Shape-only thermal coverage does not establish within-shape temperature peaks.\nBoth guard variants retain fresh RVV/IME ISA checks; scalar is unchanged. Numeric objects match. Poison/check/printing remain per call.',fontsize=8)
    fig.tight_layout(rect=(0,.155,1,.915))
    for ext in ('png','pdf'):fig.savefig(a.output/f'entry-observer-effects.{ext}',dpi=180)
    (a.output/'figure-manifest.json').write_text(json.dumps(dict(matplotlib=matplotlib.__version__,script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),inputs={n:hashlib.sha256((a.analysis/n).read_bytes()).hexdigest() for n in ('groups.csv','effects.csv','pmu-groups.csv','pmu-effects.csv')}),indent=2)+'\n')
if __name__=='__main__':main()
