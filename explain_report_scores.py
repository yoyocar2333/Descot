"""Explain frozen report scores using the exact pinned author criticality.

No scheduler modification, routing, physical compilation or sampling runs.
Extract only the author's pure criticality function, then check its values
against complete frozen schedules and the recorded next-front witness.
"""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results/post_report_feedback_2026-11-30'
PIN='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca'


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    repo=ROOT.parent/'external/wisq';source=repo/'src/wisq/sarouting.py'
    actual=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    if actual!=PIN:raise ValueError('Wrong upstream revision')
    if subprocess.check_output(['git','-C',str(repo),'diff','HEAD','--','src/wisq'],text=True):
        raise ValueError('Pinned author source changed')
    frozen=json.loads((ROOT/'results/author_native_two_2026-11-28/freeze.json').read_text())
    if sha(source.read_bytes())!=frozen['upstream_sarouting_sha256']:
        raise ValueError('Author file differs from frozen reference')
    tree=ast.parse(source.read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='build_crit_dict_fast')
    scope={}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),scope)
    witness=json.loads((ROOT/'results/analysis/summary.json').read_text())['lookahead_witnesses'][0]
    inp_path=ROOT/'inputs'/witness['instance']/'input.json';inp=json.loads(inp_path.read_text())
    crit=scope['build_crit_dict_fast'](inp['gates']);mapping=dict(inp['mapping']);width=inp['architecture']['width']
    archive=ROOT/'archives/phase1_snapshot.zip'
    h=json.loads((ROOT/'archives/manifest.json').read_text())[archive.name]['sha256']
    if sha(archive.read_bytes())!=h:raise ValueError('Frozen archive differs')
    def terms(ids):return [dict(gate_id=i,operation=inp['ops'][i],qubits=inp['gates'][i],criticality=crit[i]) for i in ids]
    def bends(gate,path):
        if len(gate)!=2:raise ValueError('This witness contains CNOTs only')
        full=[mapping[gate[0]],*path,mapping[gate[1]]]
        directions=[(b%width-a%width,b//width-a//width) for a,b in zip(full,full[1:])]
        if not all(abs(x)+abs(y)==1 for x,y in directions):raise AssertionError('Nonlocal frozen path')
        return sum(a!=b for a,b in zip(directions,directions[1:]))
    records=[]
    with zipfile.ZipFile(archive) as z:
        raw={name:json.loads(z.read(f'dascot_phase1/results/routing/{witness["instance"]}/{name}_s3.json'))
             for name in ('one_pool16','two_pool16')}
    t=witness['front_index']
    assert witness['seed']==3
    assert raw['one_pool16']['steps'][:t]==raw['two_pool16']['steps'][:t]
    assert len(raw['one_pool16']['fronts'][t]['candidates'])==16
    assert [c['order'] for c in raw['one_pool16']['fronts'][t]['candidates']]==[
        c['order'] for c in raw['two_pool16']['fronts'][t]['candidates']]
    for name,r in raw.items():
        current=r['fronts'][t]['chosen'];future=r['fronts'][t+1]['candidates'][0]
        saved=witness['one_step_choice' if name=='one_pool16' else 'two_step_choice']
        assert current['ids']==saved['ids']==[row[0] for row in r['steps'][t]]
        assert current['order']==saved['order']
        ct,ft=terms(current['ids']),terms(future['ids'])
        now=sum(x['criticality'] for x in ct);later=sum(x['criticality'] for x in ft)
        assert now==74 and later==(61 if name=='one_pool16' else 62)
        assert (now,later,now+later)==(saved['now'],saved['future'],saved['progress'])
        assert r['time_steps']==len(r['steps'])==witness['final_depths'][0 if name=='one_pool16' else 1]
        # At the actual successor, the first stream order is the exact
        # criticality/ID order used by the saved witness's greedy rollout.
        done={g[0] for step in r['steps'][:t+1] for g in step};blocked=set();front=[]
        for i,gate in enumerate(inp['gates']):
            if i in done:continue
            if not blocked.intersection(gate):front.append(i)
            blocked.update(gate)
        canonical=sorted(range(len(front)),key=lambda j:(-crit[front[j]],front[j]))
        assert future['order']==canonical
        assert set(future['ids'])<=set(front)
        corner_rows=[dict(gate_id=i,full_contact_path_bends=bends(g,path)) for i,g,path in r['steps'][t]]
        records.append(dict(method=name,current_terms=ct,next_greedy_terms=ft,
            current_reward=now,next_reward=later,two_step_reward=now+later,
            final_abstract_routing_time_steps=r['time_steps'],
            current_route_corners=corner_rows,current_total_corners=sum(x['full_contact_path_bends'] for x in corner_rows),
            corner_scope='Static geometry diagnostic with both data endpoints included. No patch rotation, duration, LER or penalty inferred.'))
    result=dict(instance=witness['instance'],seed=3,decision=t+1,
        scope='Read-only arithmetic/geometry replay of frozen development data',
        source=dict(wisq_commit=PIN,sarouting_sha256=sha(source.read_bytes()),
                    function='build_crit_dict_fast',function_first_line=node.lineno,
                    input_sha256=sha(inp_path.read_bytes()),archive_sha256=h),
        same_state_and_16_candidate_orders=True,records=records,
        new_routing_executions=0,new_physical_compilations=0,new_shots=0,
        physical_time_steps=None,qec_rounds=None,stim_tick=None)
    OUT.mkdir(parents=True,exist_ok=True)
    target=OUT/'score_decomposition.json';data=json.dumps(result,indent=2)+'\n'
    if target.exists() and target.read_text()!=data:raise FileExistsError('Preserve differing replay')
    target.write_text(data)
    print('PASS: original criticality gives74=10+10+6*9; successor61=5*9+2*8 and62=6*9+8')
    print('Frozen CNOT full-contact path bends28/26 are diagnostics, not rotation counts or physical time')
    print('0 new routing executions;0 physical compilations;0 new shots')


if __name__=='__main__':main()
