"""Exact frozen native geometry and complete emitted event timeline."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch

ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
plt.rcParams.update({'font.size':10,'svg.hashsalt':'native-graphstate-2026-12-07'})


def save(fig,name):
    file=ROOT/'figures'/f'{name}.svg';file.parent.mkdir(exist_ok=True)
    fig.savefig(file,bbox_inches='tight',metadata={'Date':None})
    file.write_text('\n'.join(s.rstrip() for s in file.read_text().splitlines())+'\n')
    fig.savefig(Path('/tmp')/f'{name}.png',dpi=150,bbox_inches='tight');plt.close(fig);print(file)


def plots():
    analysis=json.loads((OUT/'analysis.json').read_text());rows={r['mode']:r for r in analysis['candidates']}
    p=json.loads((OUT/'artifacts/program.json').read_text());n=p['logical_qubits'];positions=[(3*q,3*q) for q in range(n)]
    colors=['#236bb5','#d77c19'];fig,axes=plt.subplots(1,2,figsize=(11.5,6.3))
    labels={'author':'Author: native criticality tie','native_order_descending':'Descending: tested-order control'}
    for ax,mode in zip(axes,['author','native_order_descending']):
        routes=json.loads((OUT/'artifacts'/mode/'routes.json').read_text());middle=sorted([r for r in routes.values() if r['native_slot']==1],key=lambda r:r['qubits'])
        for r,col in zip(middle,colors):
            path=r['full_native_xy'];ax.plot([x for x,y in path],[y for x,y in path],color=col,lw=2.8,zorder=3)
            for x,y in r['reserved_xy']:
                if (x,y) not in positions:ax.add_patch(Rectangle((x-.34,y-.34),.68,.68,fc=col,alpha=.16,ec='none',zorder=2))
            c,t=r['qubits'];x,y=positions[c];ax.plot(x,y,'o',color=col,ms=6,zorder=7)
            x,y=positions[t];ax.plot(x,y,'+',color=col,ms=13,mew=2,zorder=7)
        orientations=middle[0]['orientation_before']
        for q,(x,y) in enumerate(positions):
            ax.add_patch(Rectangle((x-.43,y-.43),.86,.86,fc='#f5f5f5',ec='#444',lw=1.1,zorder=4))
            zvertical=not orientations[q]
            for d in (-1,1):
                if zvertical:ax.plot([x-.4,x+.4],[y+d*.43]*2,color='#357e64',lw=3,zorder=5)
                else:ax.plot([x+d*.43]*2,[y-.4,y+.4],color='#357e64',lw=3,zorder=5)
            ax.text(x,y+.69,f'q{q}',ha='center',va='bottom',weight='bold')
        ax.set(xlim=(-.7,10.7),ylim=(-.7,10.7),xticks=range(11),yticks=range(11),xlabel='Native face X',ylabel='Native face Y')
        ax.grid(color='#e5e7eb',lw=.7);ax.set_aspect('equal');ax.set_axisbelow(True)
        r=rows[mode];ax.set_title(f"{labels[mode]}\nfull circuit: {r['native_total_ancilla_faces']} ancilla faces; {r['native_total_full_contact_bends']} contact bends",pad=18,fontsize=11)
    fig.suptitle('Same complete public graph state; different legal native paths',fontsize=15,weight='bold',y=1.01)
    fig.legend(handles=[Patch(color=colors[0],label='CZ(0,3) / native CX part'),Patch(color=colors[1],label='CZ(1,2) / native CX part'),Patch(color='#357e64',label='Physical Z-boundary direction')],loc='lower center',bbox_to_anchor=(.5,-.04),ncol=3,frameon=False)
    m=rows['author']['metrics'];fig.text(.5,-.075,f"Middle parallel front shown. All candidates retain the same 11 x 11 board, {m['scmr_routing_time_steps']} SCMR slots and {m['emitted_moments']} emitted moments ({m['stim_ticks']} Stim TICK).",ha='center',fontsize=10)
    save(fig,'native_graphstate_geometry_2026-12-07')

    timeline=json.loads((OUT/'artifacts/author/original_z/timeline.json').read_text());events=timeline['events']
    fig,ax=plt.subplots(figsize=(12.8,6.4));fig.subplots_adjust(bottom=.25,top=.84)
    total=timeline['metrics']['emitted_moments'];cx_groups={};connector_x={}
    for e in events:
        if e['name']=='cx':cx_groups.setdefault((e['start_moment'],e['end_moment']),[]).append(e['id'])
    for (a,b),ids in cx_groups.items():
        for i,source_id in enumerate(sorted(ids)):connector_x[source_id]=(a+b)/2+8*(i-(len(ids)-1)/2)
    for q in range(n):ax.broken_barh([(0,total)],(q-.23,.46),facecolors='#edf0f4',edgecolors='none')
    for e in events:
        a,b=e['start_moment'],e['end_moment'];kind=e['name'];qs=e['qubits'];original=p['original_operations'][e['original_source_id']]['name']
        if kind=='h':
            color='#198270' if original=='h' else '#6aaea1';q=qs[0]
            ax.broken_barh([(a,b-a)],(q-.23,.46),facecolors=color,edgecolors='white',lw=.6)
            ax.text((a+b)/2,q,'H',ha='center',va='center',color='white',fontsize=9)
        elif kind=='cx':
            c,t=qs;mid=connector_x[e['id']]
            for q in qs:ax.broken_barh([(a,b-a)],(q-.23,.46),facecolors='#236bb5',edgecolors='white',lw=.6)
            ax.plot([mid,mid],[c,t],color='#174575',lw=1.8);ax.plot(mid,c,'o',color='white',ms=5);ax.plot(mid,t,'+',color='white',ms=11,mew=2)
            ax.text(mid+4,c+.35,f"CX / CZ#{e['original_source_id']}",fontsize=8,color='#174575')
        elif kind=='measure':ax.broken_barh([(a,b-a)],(qs[0]-.23,.46),facecolors='#7958a6',edgecolors='white',lw=.6)
    ax.set(yticks=range(n),yticklabels=[f'q{q}  XY={positions[q]}' for q in range(n)],xlabel='Actual emitted-moment boundary (not QEC rounds, LS tau, or ns)',xlim=(0,total+5),ylim=(n-.45,-.65))
    ax.grid(axis='x',color='#eee');ax.set_axisbelow(True);ax.spines[['top','right','left']].set_visible(False)
    ax.set_title('Complete source timeline: 4 H + 4 CZ + barrier + 4 original readouts\nAll 12 physical logical-H operations retained in the exact CZ expansion',weight='bold',fontsize=13,pad=18)
    fig.legend(handles=[Patch(color='#198270',label='Original H'),Patch(color='#6aaea1',label='H in exact CZ expansion'),Patch(color='#236bb5',label='Native CX interval'),Patch(color='#7958a6',label='Original terminal readout'),Patch(color='#edf0f4',label='Protected idle')],loc='lower center',bbox_to_anchor=(.5,.045),ncol=3,frameon=False)
    fig.text(.5,.015,'Bars show full gate intervals; connectors are separated for legibility. All data stay live; terminal classical latency is uncalibrated.',ha='center',fontsize=9)
    save(fig,'native_graphstate_timeline_2026-12-07')


if __name__=='__main__':plots()
