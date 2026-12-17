"""1217 import review. No sampling, detector model, scheduling changes or timed claims."""
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
import json
import lzma
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import stim
import pymatching
from geometry import shapes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PEER = ROOT/'1217/tactical_phase1_2026-12-16'
BACKEND = ROOT.parent/'external/circls-1217'
ADDER = ROOT/'results/adder_correction_2026-12-17'
sys.path[:0] = [str(PEER),str(BACKEND)]
import verify_primitives_stim as rot
import verify_kovalq_2d_stim as k
import run_phase1_matrix as phase
import tactical_scheduler as ts


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def matrix():
    with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), patch.object(
            phase,'__file__',str(Path(tmp)/'runner.py')):
        phase.main()
        actual = json.loads((Path(tmp)/'phase1_summary.json').read_text())
    saved = json.loads((PEER/'phase1_summary.json').read_text())
    for row in actual+saved:
        del row['search_cost']['cpu_seconds']
    assert actual==saved
    subset = [x for x in actual if x['circuit']=='Circuit_E_simon_n6' and
              x['feature_set']=='1T_CX_2T_Rot' and x['scheduler']=='Mode2_TwoStep']
    ops = phase._simon_n6_ops()
    # Canonical contact pair, identical geometry to the peer's physical example.
    state = ts.TacticalState({0:(2,0),1:(0,2)},{0:'H',1:'H'},frozenset())
    cfg = ts.TacticalConfig(width=4,height=4,allow_1tick_cnot=True)
    actions = ts.generate_legal_actions(state,[ts.GateOp(0,'cx',(0,1))],cfg)
    trial = next(x for x in actions if x['type']=='cx_1tick')
    return dict(matched=len(actual),results=Counter(x['status'] for x in actual),
                simon_two_step_no_free_move=Counter(x['status'] for x in subset),
                simon=Counter(op.name for op in ops),peer_lease=trial['ancilla_tiles'],
                missing=sorted({(1,1),(1,2),(2,1),(2,2)}-set(trial['ancilla_tiles'])))


def rotation_flows(c,d):
    # Open the rotated memory experiment on both sides. Map anti-commuting
    # logical representatives from the initial to the rotated patch.
    start = d*(d-1)
    row = [start+j for j in range(d)]
    col = [start+j*d for j in range(d)]
    bare = stim.Circuit()
    for op in c.without_noise():
        if op.name in ('DETECTOR','OBSERVABLE_INCLUDE'):
            continue
        if op.name in ('R','M') and set(t.value for t in op.targets_copy())==set(range(start,start+d*d)):
            continue
        bare.append(op)
    def string(axis,qs):
        p = stim.PauliString(c.num_qubits)
        for q in qs:
            p[q] = axis
        return p
    flows = [stim.Flow(input=string(b,source),output=string(b,target))
             for b,source,target in [('X',row,col),('Z',col,row)]]
    return [None if r is None else len(r) for r in bare.solve_flow_measurements(flows)]


def rotation_counts():
    # Stop before the peer's DEM or sampling path. Count actual emitted MPP layers.
    class Stop(Exception):
        pass

    class Recorder(stim.Circuit):
        def detector_error_model(self, **kw):
            stages = sys._getframe(1).f_locals['stages']
            rounds = sum(op.name=='DEPOLARIZE1' for op in self)
            assert rounds==sum(s[-1] for s in stages)
            raise Stop(dict(xz_flow_lengths=rotation_flows(self,d),emitted=rounds,interior=rounds-stages[0][-1]-stages[-1][-1],
                            corner_sum=sum(s[3] for s in stages),
                            largest_active=max(len(op.targets_copy()) for op in self
                                               if op.name=='DEPOLARIZE1'),
                            observables=self.num_observables,detectors=self.num_detectors))

    ns = SimpleNamespace(**vars(stim))
    ns.Circuit = Recorder
    data = json.loads((PEER/'stim_verification.json').read_text())
    result = []
    with patch.object(rot,'stim',ns):
        for old in data['gradual_rotations']:
            d,mode = old['distance'],old['mode']
            try:
                rot.verify_gradual_rotation_stim(d,mode)
            except Stop as exc:
                r, = exc.args
                assert old['total_rounds']==r['corner_sum'] and r['detectors']==old['num_detectors']
                result.append(dict(d=d,mode=mode,table_formula=2*d+2 if mode=='sequential' else d+3,**r))
            else:
                raise AssertionError('builder changed')
    return result


def split_conflicts(c):
    """Strictly preserve pair order. Insert a barrier before any reused CX operand."""
    result = stim.Circuit()
    used = set()
    for op in c:
        if op.name=='TICK':
            used.clear()
        if op.name!='CX':
            result.append(op)
            continue
        qs = [t.value for t in op.targets_copy()]
        for a,b in zip(qs[::2],qs[1::2],strict=True):
            if a in used or b in used:
                result.append('TICK')
                used.clear()
            result.append('CX',[a,b])
            used.update((a,b))
    return result


def logical_flows(by_column, separate=False):
    """Expose both encoded data boundaries. Keep all three pre, merge and post rounds."""
    original,_ = k.build_kovalq_1beat_circuit((0,2),p_noise=0)
    data = k.tile_qubits(0,2)|k.tile_qubits(2,0)
    core = stim.Circuit()
    removed,split = [],[]
    conflicts = []
    for op in original:
        qs = [t.value for t in op.targets_copy()]
        if op.name=='CX' and len(set(qs))!=len(qs):
            conflicts.append(core.num_ticks)
        if op.name in ('DETECTOR','OBSERVABLE_INCLUDE'):
            continue
        if op.name in ('R','M') and set(qs)==data:
            removed.append(op.name)
            continue
        if op.name in ('M','MX') and len(qs)==18:
            row = 1 if op.name=='M' else 2
            assert set(qs)==k.tile_qubits(row,1)|k.tile_qubits(row,2)
            split.append(op.name)
            if by_column:
                core.append(op.name, sorted(k.tile_qubits(1,row)|k.tile_qubits(2,row)))
                continue
        core.append(op)
    assert removed==['R','M'] and split==['M','MX']

    if separate:
        core = split_conflicts(core)
        conflicts = []
        for op in core:
            if op.name=='CX':
                qs = [t.value for t in op.targets_copy()]
                assert len(qs)==len(set(qs))

    def pauli(axis,r,c):
        p = stim.PauliString(core.num_qubits)
        for j in range(k.D):
            p[k.q_idx(r*k.D+(j if axis=='X' else 0),c*k.D+(j if axis=='Z' else 0))] = axis
        return p
    xc,zc,xt,zt = [pauli(axis,r,c) for r,c in [(0,2),(2,0)] for axis in 'XZ']
    inputs,outputs = [xc,zc,xt,zt],[xc*xt,zc,xt,zc*zt]
    solutions = core.solve_flow_measurements([stim.Flow(input=p,output=q)
                                             for p,q in zip(inputs,outputs)])
    result = {}
    for name,p,q,recs in zip(('Xc','Zc','Xt','Zt'),inputs,outputs,solutions):
        result[name] = None
        if recs is not None:
            for sign in (1,-1):
                if core.has_flow(stim.Flow(input=p,output=sign*q,measurements=recs)):
                    result[name] = dict(sign=sign,records=recs)
                    break
            assert result[name] is not None
    return dict(flows=result, ticks=core.num_ticks, simultaneous_cx_conflicts=conflicts,
                original_observables=original.num_observables,
                open_core_sha256=hashlib.sha256(str(core).encode()).hexdigest())


def circls():
    rev = subprocess.check_output(['git','-C',str(BACKEND),'rev-parse','HEAD'],text=True).strip()
    assert rev=='1501f632f28e54188e57042abeaf450c3a300870'
    assert not subprocess.check_output(['git','-C',str(BACKEND),'status','--porcelain'])
    import run_circls_lturn_verified as cl
    cases = []
    def build(name,patches,target):
        init = {p.name:'Z' for p in patches}
        init[patches[0].name] = 'X'
        exp = cl.RoutedMultiPatchLSExperiment(patches,target,initial_states=init,measure_states=init,
                rounds_init=cl.D,rounds=cl.D,noise_params=cl.NP,seam=True)
        c = exp.build()
        cases.append(dict(name=name,target=target,qubits=c.num_qubits,observables=c.num_observables,
                          ticks=c.num_ticks,patches=len(patches)))
    with patch.object(cl,'run_circls_case',build),redirect_stdout(io.StringIO()):
        cl.main()
    return dict(revision=rev,cases=cases)


def adder():
    """Screen the actual selected launches without altering any frozen schedule."""
    raw = ADDER/'raw.jsonl.xz'
    summary = json.loads((ADDER/'summary.json').read_text())
    assert digest(raw)==summary['raw_sha256']
    boards = json.loads((ROOT/'results/public_adder_2026-12-16/freeze.json').read_text())['boards']
    rows = []
    with lzma.open(raw,'rt') as f:
        next(f)
        for line,ref in zip(f,summary['jobs'],strict=True):
            x = json.loads(line)
            assert x['job']==ref['job']
            row = x['row']
            arch = boards[x['job'][1]]
            w,h = arch['width'],arch['height']
            stats = Counter()
            hits = []
            for step,front in zip(row['steps'],row['timeline']['fronts'],strict=True):
                pos,ori = front['positions'],front['orientations']
                fixed = set(pos.values())|set(arch['magic_states'])
                for rid,qs,path in step:
                    if len(qs)!=2:
                        continue
                    stats['cx'] += 1
                    c,t = map(str,qs)
                    blocked = (fixed-{pos[c],pos[t]})|set(front['occupied'])
                    other = {v for i,_,route in step if i!=rid for v in route}
                    found = set()
                    for a in shapes(w,h,pos[c],pos[t],ori[c],ori[t],blocked):
                        tag = 'arm' if any(a.extensions) else 'square'
                        found.add(tag+'_space')
                        if a.footprint & other:
                            continue
                        found.add(tag+'_parallel')
                        key = tag+('_rotate'+str(len(a.turn_first)) if a.turn_first else '_aligned')
                        found.add(key)
                        hits.append([rid,front['time'],key,a.bell,a.extensions,a.turn_first])
                    stats.update(sorted(found))
            assert stats['cx']==195
            rows.append(dict(job=x['job'],counts=dict(stats),hits=hits))
    return dict(parent=summary['raw_sha256'],rows=rows)


def report():
    assert sys.version_info[:2]==(3,12) and stim.__version__=='1.16.0' and pymatching.__version__=='2.4.0'
    return dict(peer='26dd2f39c9e13a8b2d2f1fcd938171402d5c3908',python=sys.version.split()[0],
                inputs={str(p.relative_to(ROOT)):digest(p) for p in
                        [*sorted((ROOT/'1217').glob('**/*.*')),HERE/'geometry.py',Path(__file__)]
                        if p.is_file() and '__pycache__' not in p.parts},
                matrix=matrix(),rotation=rotation_counts(),rows=logical_flows(False),
                columns=logical_flows(True),split_columns=logical_flows(True,True),
                circ=circls(),adder=adder(),new_shots=0,mu=0)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('validation requires assertions')
    out = json.dumps(report(),sort_keys=True,indent=1)+'\n'
    if sys.argv[1:]==['--verify']:
        assert out==(HERE/'summary.json').read_text()
        print('verified')
    else:
        print(out,end='')
