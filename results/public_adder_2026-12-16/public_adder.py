"""Full QASMBench adder. Keep the fixed upstream routers and frozen Joint compiler."""
import json
import lzma
from pathlib import Path
import random
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from qiskit import qasm2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOINT = ROOT/'reviews/peer_supply_2026-12-15'
PEER = ROOT/'reviews/adder_6x5_2026-12-15'
sys.path.insert(0,str(JOINT))
import joint
from joint import m, sha, require, binary
from core import load_core
from run_public_audit import inspect_qasm

UP = m.base.UP
m.base.WORK = UP.parent/'wisq-public-adder-20261216'
SOURCE = HERE/'adder_n28.qasm'
SOURCE_SHA = '18ffaae6478e1b9ab873e12035cb3071d826e27d4f51d1c77ec6685206b3a3cf'
CPU = 30
BOARDS = ('square','grid')
PAIRS = [('uniform','demand'),('checker','demand'),('checker','overlap'),('uniform','overlap')]


def lower(path, dest):
    """Preserve both classical registers and make CCX boundaries explicit on all three wires."""
    require(sha(path.read_bytes())==SOURCE_SHA,'public source changed')
    qc = qasm2.load(path,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    target = qc.copy_empty_like()
    spans = []
    for inst in qc.data:
        start = len(target.data)
        if inst.operation.name=='ccx':
            target.barrier(*inst.qubits)
            definition = inst.operation.definition
            for op in definition.data:
                target.append(op.operation,[inst.qubits[definition.find_bit(q).index] for q in op.qubits])
            target.barrier(*inst.qubits)
        else:
            target.append(inst.operation,inst.qubits,inst.clbits)
        spans.append([start,len(target.data)])
    dest.write_text(qasm2.dumps(target)+'\n')
    p = m.complete_source(dest)
    require(p['logical_qubits']==28 and p['classical_bits']==56 and
            p['operation_counts']==dict(cx=195,h=48,x=13,t=96,tdg=72,measure=28,barrier=49),
            'public expansion')
    require(p['terminal_readout']==[dict(qubit=i,classical_bit=28+i) for i in range(28)],'wiring')
    m.parents(p,p['routed_source_ids'])
    return p,spans


def boards():
    core = load_core(UP)
    with lzma.open(PEER/'peer.json.xz','rt') as f:
        peer = json.load(f)
    def tiles(coords):
        return [y*13+x for x,y in coords]
    return dict(square=core['architecture'].square_sparse_layout(28,'all_sides'),
                grid=dict(width=13,height=11,alg_qubits=tiles(peer['slots']),magic_states=tiles(peer['sites'])))


def orientation(mapping,width,style):
    return {q:0 if style=='uniform' else (p%width//2+p//width//2)%2 for q,p in mapping}


def profile(board,style,mode):
    return dict(joint.profile(10,100,mode),id=f'public-adder-{board}-{style}-{mode}',
                initial_orientation=style, factory_Z_vertical=[65,77] if board=='grid' else [],
                t_transport='Joint ZZ, horizontal factory Z except explicitly vertical ports. H swaps X/Z.',
                policy='Native criticality. Fixed data. No Rotate. Cold demand or sole CX parent launch.')


class Clock(joint.Joint):
    def __init__(self,*args,board,style,mode,**kwargs):
        super().__init__(*args,mode=mode,tau=10,pct=100,tape=0,**kwargs)
        self.spec = profile(board,style,mode)
        self.orientation = orientation(self.mapping.items(),self.width,style)
        for e in self.events:
            e['orientation_after'] = self.orientation[e['qubits'][0]]

    def neighbors(self,tile,axis=None):
        if axis==0 and tile in self.spec['factory_Z_vertical']:
            axis = 1
        return super().neighbors(tile,axis)

    def recover_orientation(self,ready):
        return False


def plan():
    p = m.frozen(m.HERE)
    with TemporaryDirectory() as d:
        program,spans = lower(SOURCE,Path(d)/'expanded.qasm')
    files = [HERE/'public_adder.py',SOURCE,PEER/'peer.json.xz',JOINT/'joint.py',m.HERE/'protocol.json',
             ROOT/'core.py',ROOT/'run_public_audit.py',ROOT/'patches/wisq-native-ta-cost-v1.patch']
    return dict(base='e5ed0f2a846402ed404c08f7af307916c0413fa7',source_repo='pnnl/QASMBench',
        source_path='large/adder_n28/adder_n28.qasm',source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',
        source_sha256=SOURCE_SHA,expanded_sha256=program['source_sha256'],program_sha256=sha(binary(program)),
        spans_sha256=sha(binary(spans)),boards=boards(),
        inputs={str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in files},
        upstream={k:sha((UP/'src/wisq'/k).read_bytes()) for k in
                  ('architecture.py','dascot.py','phased_graph.py','sarouting.py')},
        inherited={k:p[k] for k in ('environment','native_revision','native_parameters','patched_router_sha256','seed','max_steps')},
        mapping='One native build_phased_map per board, all 28 wires, seed 1001, T included, 100/.1/depth/1/depth. 300s wall cutoff. Reuse saved placement for all four jobs.',
        jobs=[[b,*pair] for b in BOARDS for pair in (PAIRS if b=='square' else reversed(PAIRS))],
        profiles=[profile(b,*pair) for b in BOARDS for pair in PAIRS],
        cpu_seconds=CPU,stopping='Single serial warm compile per job including source expansion. No retry or path cap. Reject incomplete. Mapping, control, qualification and disk archive excluded.',
        primary='Compare complete makespan of checker vs uniform within board and supply. Secondary overlap vs demand within board and style. One development source, no pooled wins. No new score.',
        diagnostics='Supply and source lower bounds, direct CX, path lengths, bends, inventory holding, critical-chain attribution. No tuning.',
        mu=0,new_shots=0,physical=False)


def mapped(board,arch,path):
    graph = load_core(UP)['phased_graph']
    qc = qasm2.load(path)
    depth = qc.depth(filter_function=lambda item:item.operation.name in ('cx','t','tdg'))
    random.seed(1001)
    np.random.seed(1001)
    wall,cpu = time.perf_counter(),time.process_time()
    pos,proxy = graph.build_phased_map(list(range(28)),qc,arch,100,.1/depth,1/depth,
                                       timeout=300,include_t=True)
    return dict(board=board,architecture=arch,mapping=pos,proxy=int(proxy),depth=depth,
                wall_s=time.perf_counter()-wall,cpu_s=time.process_time()-cpu,placement_sha256=sha(binary(pos)))


def compile_job(c,job,path,router,p):
    board,style,mode = job
    guard = m.CPUBudget(CPU)
    clocks = []
    def build(*args,**kw):
        clocks.append(Clock(*args,board=board,style=style,**kw))
        return clocks[-1]
    def frontend(src):
        return lower(src,path)[0]
    try:
        with patch.object(m,'MixedClock',build),patch.object(m,'complete_source',frontend):
            return m.compile_one(p,SOURCE,c,mode,router,guard)
    except (RuntimeError,ValueError) as exc:
        row = dict(error=str(exc),budget=guard.record(),time_step=None)
        if clocks:
            t = clocks[-1]
            row.update(at=t.now,events=t.events,fronts=t.fronts,done=sorted(t.done),stock=t.factories,
                       reservations=t.reservations)
        return row


def run(out):
    frozen = plan()
    require(binary(frozen)==(HERE/'freeze.json').read_bytes(),'frozen settings')
    require(not out.exists(),'new output path required')
    m.base.rig()
    native = m.load_router(UP,'adder_original')
    patched = m.load_router(m.base.WORK,'adder_patched')
    p = frozen['inherited']
    # Keep placement and unit controls if a later job is interrupted.
    with TemporaryDirectory() as d, lzma.open(out,'xt') as f:
        def save(row):
            print(json.dumps(row,separators=(',',':')),file=f,flush=True)
        path = Path(d)/'expanded.qasm'
        program,spans = lower(SOURCE,path)
        save(dict(expanded=path.read_text(),spans=spans))
        cases = {}
        for board in BOARDS:
            print('native mapping',board,flush=True)
            info = mapped(board,frozen['boards'][board],path)
            save(info)
            print('placement seconds',info['wall_s'],flush=True)
            c = dict(program=program,architecture=info['architecture'],mapping=info['mapping'])
            cases[board] = c
            controls = [m.route(r,c,p['seed'],False) for r in (native,patched)]
            save(controls)
            require(all(controls[0][k]==controls[1][k] for k in m.UNIT),'unit control')
        # Previous published schedule must still match before any timed jobs.
        _,ref = m.case(m.AUTHOR)
        old = m.reference(m.AUTHOR)
        for r in (native,patched):
            control = m.route(r,ref,p['seed'],False)
            save(control)
            require(all(m.base.graph.normalized(control[k])==old[k] for k in m.UNIT),'previous control')
        for job in frozen['jobs']:
            r = compile_job(cases[job[0]],job,path,patched,p)
            save(dict(job=job,row=r))
            print(job,r.get('error',r.get('timeline',{}).get('time_step')),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='freeze':
        m.write(HERE/'freeze.json',binary(plan()))
    else:
        run(Path(sys.argv[1]))
