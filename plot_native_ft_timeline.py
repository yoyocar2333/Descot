"""Render the archived same-source timeline; no execution or sampled outcomes."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT=Path(__file__).resolve().parent


def main():
    raw=ROOT/'results/native_ft_timeline_2026-12-02/artifacts'
    data=json.loads((raw/'timeline.json').read_text())
    fig,axs=plt.subplots(2,1,figsize=(12,5.7),gridspec_kw={'height_ratios':[1,4]})
    colors={'h':'#3479b0','cx':'#d77630','measure':'#4d9168'}
    for slot in (0,1):
        axs[0].broken_barh([(slot,1)],(0,1),facecolors=colors['cx'],edgecolors='white')
        ids=[str(e['id']) for e in data['events'] if e['native_slot']==slot]
        axs[0].text(slot+.5,.5,'CX source '+', '.join(ids),ha='center',va='center',color='white',fontsize=11)
    axs[0].set(xlim=(0,2),ylim=(0,1),yticks=[],xticks=[0,1,2],xlabel='Original SCMR routing slots (separate clock)')
    for q in range(4):
        axs[1].broken_barh([(0,637)],(q-.32,.64),facecolors='#e7ecf1')
    for e in data['events']:
        if e['end_moment']==e['start_moment']:continue
        a,b=e['start_moment'],e['end_moment']
        for q in e['qubits']:
            axs[1].broken_barh([(a,b-a)],(q-.32,.64),facecolors=colors[e['name']],edgecolors='white')
            if e['name']=='cx':axs[1].text((a+b)/2,q,str(e['id']),color='white',ha='center',va='center',fontsize=9)
    axs[1].invert_yaxis()
    axs[1].set(xlim=(0,637),yticks=range(4),yticklabels=['q0','q1','q2','q3'],
               xticks=[0,70,140,203,273,343,413,476,546,616,637],
               xlabel='Actual emitted compiler moments: [0, 637), 636 Stim TICK')
    axs[1].tick_params(axis='x',labelsize=8)
    axs[1].legend(handles=[Patch(facecolor=c,label=l) for c,l in [(colors['h'],'Logical H (20 wall exchanges)'),(colors['cx'],'CNOT'),(colors['measure'],'Common readout'),('#e7ecf1','Protected data wait')]],loc='upper center',bbox_to_anchor=(.5,-.2),ncol=4,frameon=False,fontsize=9)
    fig.suptitle('Complete public hs4: native parallel groups retained in restricted FT backend',fontsize=13)
    fig.text(.5,.015,'All 32 source operations / 4 original outputs retained. X uses exact Pauli frame. No QEC / tau / ns conversion.',ha='center',fontsize=9)
    fig.subplots_adjust(hspace=.7,top=.89,bottom=.23,left=.07,right=.98)
    output=ROOT/'docs/figures/native_hs4_timeline_2026-12-02.png'
    fig.savefig(output,dpi=160)
    print(output)


if __name__=='__main__':main()
