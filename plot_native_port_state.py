"""Exact observed native port/path comparison; logical block coordinates."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT=Path(__file__).resolve().parent


def main():
    raw=ROOT/'results/native_port_state_2026-12-02/artifacts'
    case=json.loads((raw/'input.json').read_text());old=json.loads((raw/'default_hs4.json').read_text())
    new=json.loads((raw/'native.json').read_text());routes=json.loads((raw/'routes.json').read_text())
    positions=[(3*q,3*q) for q in range(4)];ori=new['front_states'][0]['orientations'];w=case['architecture']['width']
    fig,axs=plt.subplots(1,2,figsize=(11,5.6));colors={'X':'#2679a9','Z':'#d17e24'}
    for ax,title,steps in [(axs[0],'Original unit-slot ports',old['steps'][0]),(axs[1],'Native ports from actual source H state',new['steps'][0])]:
        ax.set(xlim=(-.7,10.2),ylim=(10.2,-.7),aspect='equal',xticks=range(11),yticks=range(11),xlabel='Logical block x',ylabel='Logical block y',title=title)
        ax.grid(alpha=.18);ax.tick_params(labelsize=8)
        for q,((x,y),o) in enumerate(zip(positions,ori)):
            bx='X' if o else 'Z';by='Z' if o else 'X'
            for xx in (x-.25,x+.25):ax.plot([xx,xx],[y-.25,y+.25],color=colors[bx],lw=4)
            for yy in (y-.25,y+.25):ax.plot([x-.25,x+.25],[yy,yy],color=colors[by],lw=4)
            ax.text(x+.38,y-.32,f'q{q}',fontsize=10)
        for gid,qs,path in steps:
            if ax is axs[0]:
                xy=[positions[qs[0]],*((v%w,v//w) for v in path),positions[qs[1]]]
                ax.plot(*zip(*xy),'--',color='#7c6f96',lw=2)
                ax.scatter(*xy[1],color='#ad3156',marker='x',s=55,zorder=5)
            else:
                source=case['program']['routed_source_ids'][gid];r=routes[str(source)]
                ax.plot(*zip(*r['control_arm']),color='#43866b',lw=2.4)
                ax.plot(*zip(*r['target_arm']),color='#8564a0',lw=2.4)
                ax.scatter(*r['pivot_xy'],color='black',s=18,zorder=5)
                ax.text(r['pivot_xy'][0]+.25,r['pivot_xy'][1]+.45,f'CX {source}',fontsize=9)
    axs[0].text(.02,.02,'Unit-mode hash preserved.\nFixed ports differ from current H orientation.',transform=axs[0].transAxes,fontsize=8,va='bottom')
    axs[1].text(.02,.02,'All selected XY vertices retained.\nOne temporal lift at an existing turn.',transform=axs[1].transAxes,fontsize=8,va='bottom')
    fig.legend(handles=[Line2D([0],[0],color=c,lw=3,label=l) for c,l in [(colors['X'],'X wall'),(colors['Z'],'Z wall'),('#43866b','First arm (z=1)'),('#8564a0','Second arm (z=2)')]],ncol=4,loc='lower center',bbox_to_anchor=(.5,.045),frameon=False,fontsize=9)
    fig.suptitle('Native DASCOT uses the source boundary state before routing',fontsize=13)
    fig.text(.5,.015,'Observed first native slot of complete hs4; all 32 operations / 4 original outputs compiled. Logical block grid, not physical-site coordinates.',ha='center',fontsize=8)
    fig.subplots_adjust(top=.86,bottom=.2,wspace=.2,left=.06,right=.98)
    dest=ROOT/'docs/figures/native_port_state_2026-12-02.png';fig.savefig(dest,dpi=170);print(dest)


if __name__=='__main__':main()
