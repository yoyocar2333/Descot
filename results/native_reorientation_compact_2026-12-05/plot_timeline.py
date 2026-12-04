"""Plot recorded full-source compiled clocks, no new experiment or sampling."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['svg.hashsalt']='native-reorientation-2026-12-05'
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT=Path(__file__).resolve().parents[2]
rows=[('Original: no move','results/native_port_state_2026-12-02/artifacts/original_z/timeline.json'),
      ('Gallery move-rotation','results/native_reorientation_compact_2026-12-05/artifacts/original_z/timeline.json'),
      ('Move-rotation + memory','results/native_reorientation_2026-12-05/artifacts/original_z/timeline.json')]
colors={'h':'#20816c','cx':'#2266b0','measure':'#7953a4','compiler':'#cf701b'}
fig,ax=plt.subplots(figsize=(11,4.2))
for y,(label,path) in enumerate(rows):
    t=json.loads((ROOT/path).read_text());events=t.get('source_events',t.get('events'))
    intervals={(e['name'],e['start_moment'],e['end_moment']) for e in events}
    for name,a,b in sorted(intervals):
        if b>a:ax.broken_barh([(a,b-a)],(y-.28,.56),facecolors=colors[name],edgecolors='white',linewidth=.8)
        elif name=='x':ax.plot(a,y,'|',color='black',ms=12)
    for e in t.get('compiler_events',[]):
        ax.broken_barh([(e['start_moment'],e['end_moment']-e['start_moment'])],(y-.28,.56),facecolors=colors['compiler'],edgecolors='white',linewidth=.8)
        ax.text((e['start_moment']+e['end_moment'])/2,y,f"{e['end_moment']-e['start_moment']}",ha='center',va='center',color='white',fontsize=9,fontweight='bold')
    m=t['metrics'];ax.text(705,y,f"{m['stim_ticks']} TICK / {m['emitted_moments']} moments",va='center',fontsize=9)
ax.set_yticks(range(3),[x[0] for x in rows]);ax.invert_yaxis();ax.set_xlim(0,705);ax.set_xticks(range(0,701,100))
ax.set_xlabel('Actual emitted-moment boundary (not QEC rounds, tau, or ns)')
ax.set_title('Same complete public hs4: 32 source operations, four original outputs',loc='left',fontweight='bold',pad=25)
ax.spines[['top','right','left']].set_visible(False);ax.tick_params(axis='y',length=0);ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
fig.legend(handles=[Patch(color=colors[k],label=l) for k,l in [('h','Source H'),('cx','Source CX'),('compiler','Compiler identity move-rotation'),('measure','Complete readout')]],loc='lower center',ncol=4,frameon=False,bbox_to_anchor=(.49,.03),fontsize=9)
fig.text(.01,.01,'Black marks: virtual-X epochs (all four source X retained). Source H: 20 pipes / seven layers. Native CX: two parallel fronts in every record.',fontsize=8)
fig.subplots_adjust(left=.24,right=.79,top=.79,bottom=.30)
out=ROOT/'figures/native_reorientation_2026-12-05.svg';out.parent.mkdir(exist_ok=True);fig.savefig(out,bbox_inches='tight',metadata={'Date':None})
out.write_text('\n'.join(line.rstrip() for line in out.read_text().splitlines())+'\n')
fig.savefig('/tmp/dascot_dec05_timeline.png',dpi=130,bbox_inches='tight')
print(out)
