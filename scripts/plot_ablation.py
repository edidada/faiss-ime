#!/usr/bin/env python3
import argparse,csv,hashlib,json,pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def main():
 p=argparse.ArgumentParser();p.add_argument('intervals',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
 with a.intervals.open(newline='') as f:rows=list(csv.DictReader(f))
 a.output.mkdir(parents=True,exist_ok=False)
 plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
 fig,(ax,bx)=plt.subplots(1,2,figsize=(11.8,4.8),gridspec_kw={'width_ratios':[1.05,1]})
 contrasts=['online_over_workspace','workspace_over_prepacked','reserved_over_online']
 labels=['Online / fixed workspace\n(allocation/address policy)','Workspace / prepacked\n(repeated repacking)','Reserved / online\n(extra-capacity control)']
 colors=['#007c83','#b56d2d']
 for round_id,color,offset in [('r1',colors[0],-.1),('r2',colors[1],.1)]:
  subset=[r for r in rows if r['run_id']==f'ablation-20260905-alloc-{round_id}' and (r['dim'],r['nq'],r['nb'],r['reuse'])==('768','1','512','16')]
  by_label={r['contrast']:r for r in subset};assert set(by_label)==set(contrasts)
  for i,label in enumerate(contrasts):
   r=by_label[label];v=float(r['ratio']);lo=float(r['ci025']);hi=float(r['ci975'])
   ax.errorbar(v,2-i+offset,xerr=[[v-lo],[hi-v]],fmt='o',color=color,capsize=3,label=round_id if i==0 else None)
  subset=[r for r in rows if r['run_id']==f'ablation-20260905-workset-{round_id}' and r['contrast']=='output_effect_distinct']
  subset.sort(key=lambda r:int(r['reuse']));assert len(subset)==4
  x=[int(r['reuse']) for r in subset];y=[float(r['ratio']) for r in subset]
  errors=[[v-float(r['ci025']) for v,r in zip(y,subset)],[float(r['ci975'])-v for v,r in zip(y,subset)]]
  bx.errorbar(x,y,yerr=errors,marker='o',color=color,capsize=3,label=round_id)
 ax.set_yticks([2,1,0],labels=labels);ax.set_ylim(-.45,2.45);ax.axvline(1,color='#555555',ls='--',lw=1)
 ax.set_xlim(.8,4.6);ax.set_xlabel('Ratio of median full-episode times')
 ax.set_title('Database preparation controls\nd=768, M=1, N=512, R=16',fontsize=11)
 ax.grid(axis='x',alpha=.2);ax.legend(loc='lower right',title='Independent run',fontsize=8,title_fontsize=8)
 bx.set_xscale('log',base=2);bx.set_xticks([1,4,16,32],labels=[1,4,16,32]);bx.axhline(1,color='#555555',ls='--',lw=1)
 bx.set_ylim(.96,1.28);bx.set_ylabel('Retained / rolling output call time')
 bx.set_xlabel('Reuse count R (distinct queries)')
 bx.set_title('IME sensitivity to output working set\nd=128, M=64, N=512',fontsize=11)
 bx.grid(axis='y',alpha=.2);bx.legend(loc='upper left',fontsize=8)
 fig.suptitle('A100 INT8/IP: controlled cost and working-set ablations',fontsize=13)
 fig.text(.035,.02,'Source: ablation-20260905 allocation/workset runs r1 and r2 | CPU8, 1.8 GHz\nIntervals: exploratory 95% paired bootstrap, 30 repetitions, 2,000 resamples; not multiplicity adjusted.\nSome left-hand allocation groups exceed CV=10%; consult raw flags. Right-hand contrasts shown pass that gate.\nLeft counts setup + calls + release. Right sums call intervals and excludes identical poison/check observers.',fontsize=8)
 fig.tight_layout(rect=(0,.16,1,.93))
 for ext in ('png','pdf'):fig.savefig(a.output/f'ablation-effects.{ext}',dpi=180)
 metadata=dict(matplotlib=matplotlib.__version__,source=str(a.intervals),source_sha256=hashlib.sha256(a.intervals.read_bytes()).hexdigest(),script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest())
 (a.output/'figure-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n');print(json.dumps(metadata))
if __name__=='__main__':main()
