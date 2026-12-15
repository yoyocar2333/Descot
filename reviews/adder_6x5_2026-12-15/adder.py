"""Pinned peer placement, original wisq router and isolated Joint clock profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import lzma
import sys

import peer
from peer import HERE
JOINT = HERE.parent/'peer_supply_2026-12-15'
sys.path.insert(0,str(JOINT))
import joint
from joint import m, require, sha, binary

m.base.WORK = m.base.UP.parent/'wisq-adder-6x5-20261215'
# Cold, no pipeline, no transport hops. One run per cell, no seed retries.
JOBS = [('horizontal','checker','demand'),
        ('edge','uniform','demand'),('edge','checker','demand'),
        ('edge','checker','overlap'),('edge','uniform','overlap')]
LIMIT = 30
SIDE = {65,77}


def case(data,path):
    source = data['source'].encode()
    require(sha(source)==peer.HASHES[peer.QASM],'source bytes')
    path.write_bytes(source)
    program = m.complete_source(path)
    require(program['operation_counts']=={'cx':112,'t':98,'h':33}
            and program['logical_qubits']==28 and not program['classical_bits'],'full peer circuit')
    def tile(pair):
        x,y = pair
        return y*13+x
    arch = dict(width=13,height=11,alg_qubits=list(map(tile,data['slots'])),
                magic_states=list(map(tile,data['sites'])))
    mapping = [[q,tile(data['positions'][str(q)])] for q in range(28)]
    require(set(dict(mapping).values())==set(arch['alg_qubits'])-{14,128},'peer corners')
    return dict(architecture=arch,mapping=mapping,program=program)


def initial(pos,style):
    return {q:((p%13//2+p//13//2)%2 if style=='checker' else 0) for q,p in pos}


def source_parents(program,ids):
    # Extend MixedClock only to unconditional T gates at input.
    ops = program['operations']
    roots = [ops[sid]['name']=='t' and not ops[sid]['predecessors'] for sid in ids]
    other = m_parents(program,[sid for sid,root in zip(ids,roots) if not root])
    values = iter(other.values())
    return {i:None if roots[i] else next(values) for i,sid in enumerate(ids) if ops[sid]['name']=='t'}


m_parents = m.parents


def profile(ports,style,mode):
    return dict(joint.profile(10,100,mode),id=f'adder-{ports}-{style}-{mode}',
                initial_orientation=style, factory_Z_vertical=sorted(SIDE) if ports=='edge' else [],
                t_transport='Joint ZZ, horizontal factory Z except listed vertical sites, data Z after H',
                policy='Literal native criticality. Static data. No physical rotation. H swaps X/Z.')


class Static(joint.Joint):
    def __init__(self,*args,ports,style,mode,**kwargs):
        self.ports_style = ports
        with patch.object(m,'parents',source_parents):
            super().__init__(*args,tau=10,pct=100,tape=0,mode=mode,**kwargs)
        self.spec = profile(ports,style,mode)
        self.orientation = initial(self.mapping.items(),style)
        for e in self.events:
            e['orientation_after'] = self.orientation[e['qubits'][0]]

    def neighbors(self,tile,axis=None):
        # The same factory-axis query is used in candidate construction and launch.
        if self.ports_style=='edge' and tile in SIDE and axis==0:
            axis = 1
        return super().neighbors(tile,axis)

    def request(self,ready,phase):
        if phase=='cx_launch':
            ready = {i:self.program['routing_gates'][i] for i,parent in self.parents.items()
                     if (parent is None or parent in self.started) and self.source_ids[i] not in self.started}
        super().request(ready,phase)

    def recover_orientation(self,ready):
        return False


def plan():
    d = peer.read()
    p = m.frozen(m.HERE)
    with TemporaryDirectory() as tmp:
        c = case(d,Path(tmp)/peer.QASM)
    require(initial(c['mapping'],'checker')=={int(i):v for i,v in d['initial'].items()},'orientation')
    return dict(base='8646997a0f44a3c7532a5629c89c7fcb2f98033f',peer=peer.REV,peer_sources=peer.HASHES,
        case_sha256=sha(binary(c)),inputs={str(f.relative_to(m.ROOT)):sha(f.read_bytes()) for f in
            [Path(__file__),HERE/'peer.py',HERE/'peer.json.xz',JOINT/'joint.py',m.HERE/'protocol.json']},
        inherited={k:p[k] for k in ('environment','native_revision','patched_router_sha256','native_parameters','max_steps','seed')},
        jobs=JOBS,profiles=[profile(*args) for args in JOBS],cpu_seconds=LIMIT,
        stopping='One serial warm compile per job. No retry. Retain failure with null time step. No L cap.',
        metrics='Full makespan, warm wall excluding fixed placement, direct CX count. Compare styles within edge/mode and supply within edge/style. No speed inference.',
        scope='Peer development only. No benchmark promotion, coded or noisy execution. No default policy change.')


def run(output):
    require(binary(plan())==(HERE/'freeze.json').read_bytes(),'freeze')
    m.base.rig()
    native = m.load_router(m.base.UP,'adder_native')
    patched = m.load_router(m.base.WORK,'adder_trial')
    with TemporaryDirectory() as tmp, lzma.open(output,'xt') as stream:
        path = Path(tmp)/peer.QASM
        c = case(peer.read(),path)
        p = m.frozen(m.HERE)
        controls = [m.route(r,c,p['seed'],False) for r in [native,patched]]
        require(all(controls[0][k]==controls[1][k] for k in m.UNIT),'unit mismatch')
        print(json.dumps(controls),file=stream)
        for ports,style,mode in JOBS:
            guard = m.CPUBudget(LIMIT)
            clocks = []
            def build(*a,**kw):
                clocks.append(Static(*a,ports=ports,style=style,**kw))
                return clocks[-1]
            try:
                with patch.object(m,'MixedClock',build):
                    row = m.compile_one(p,path,c,mode,patched,guard)
            except RuntimeError as exc:
                clock = clocks[-1]
                row = dict(error=str(exc),budget=guard.record(),time_step=None,at=clock.now,
                           done=sorted(clock.done),stock=clock.factories,events=clock.events,
                           reservations=clock.reservations,fronts=clock.fronts)
            print(json.dumps(dict(job=[ports,style,mode],row=row),separators=(',',':')),file=stream)


if __name__=='__main__':
    if sys.argv[1]=='freeze':
        m.write(HERE/'freeze.json',binary(plan()))
    else:
        run(Path(sys.argv[1]))
