"""Draw full actual five-data-patch coded-clock records, not routing proxies."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg');matplotlib.rcParams['svg.hashsalt']='native-lpn-2026-12-06'
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
r=json.loads((OUT/'artifacts/original_z/timeline.json').read_text());events=r['events'];end=r['metrics']['emitted_moments']
colors={'h':'#20816c','cx':'#2266b0','measure':'#7953a4'}
fig,ax=plt.subplots(figsize=(11,4.6))
for q in range(5):ax.broken_barh([(0,end)],(q-.26,.52),facecolors='#eceff2')
for e in events:
    a,b=e['start_moment'],e['end_moment'];name=e['name']
    if b<=a:continue
    for q in e['qubits']:
        ax.broken_barh([(a,b-a)],(q-.26,.52),facecolors=colors[name],edgecolors='white',linewidth=.8)
        if name=='h':ax.text((a+b)/2,q,f"H {e['orientation_before'][q]}>{e['orientation_after'][q]}",ha='center',va='center',color='white',fontsize=8)
    if name=='cx':
        c,t=e['qubits'];x=(a+b)/2;ax.plot([x,x],[c,t],color='#133f70',lw=1.8);ax.plot(x,c,'o',color='white',ms=5);ax.plot(x,t,'+',color='white',ms=9,mew=2)
        ax.text(x+5,(c+t)/2,f"CX#{e['id']}",fontsize=8,color='#133f70',va='center')
ax.set_yticks(range(5),[f'q{q}  block XY=({3*q},{3*q})' for q in range(5)]);ax.invert_yaxis();ax.set_xlim(0,430)
ax.set_xlabel('Actual emitted-moment boundary (not QEC rounds, tau, or ns)')
ax.set_title('Complete public LPN: all 16 source operations and five original outputs',loc='left',fontweight='bold',pad=18)
ax.spines[['top','right','left']].set_visible(False);ax.tick_params(axis='y',length=0)
ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
fig.legend(handles=[Patch(color=colors[k],label=l) for k,l in [('h','9 source H, physical orientation 0/1'),('cx','2 native source CX'),('measure','5 original readouts')]]+[Patch(color='#eceff2',label='Protected idle')],loc='lower center',ncol=2,frameon=False,bbox_to_anchor=(.54,.02),fontsize=9)
fig.text(.02,.01,'Full clock: 426 Stim TICK / 427 emitted moments. All data stay live. Terminal classical processing latency remains uncalibrated.',fontsize=8)
fig.subplots_adjust(left=.24,right=.97,top=.85,bottom=.31)
path=ROOT/'figures/native_lpn_2026-12-06.svg';fig.savefig(path,bbox_inches='tight',metadata={'Date':None})
path.write_text('\n'.join(x.rstrip() for x in path.read_text().splitlines())+'\n');fig.savefig('/tmp/dascot_dec06_timeline.png',dpi=130,bbox_inches='tight');print(path)
