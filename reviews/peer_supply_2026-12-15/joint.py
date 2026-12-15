"""Development sensitivity only. Keep the published TA and native code immutable."""
from functools import partial
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import lzma
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'results/native_mixed_supply_2026-12-15'))
import mixed as m
from mixed import require, sha, binary

m.base.WORK = m.base.UP.parent/'wisq-joint-review-20261215'
# tau, acceptance in percent, number of paired tapes for the author circuit.
GRID = [(10, 100, 1), (10, 85, 32), (2, 40, 32), (3, 60, 32)]


def accepted(tape, site, attempt, pct):
    """Only query on completion. Same uniform variate across modes and profiles."""
    key = f'peer-review-v1/{tape}/{site}/{attempt}'.encode()
    return int(sha(key), 16) * 100 < pct * (1 << 256)


def profile(tau, pct, mode):
    require(tau in (2, 3, 10) and 0 < pct <= 100, 'invalid factory')
    return dict(m.PROFILE, id=f'joint-v1-{tau}-{pct}-{mode}', units='abstract joint steps',
                costs=dict(m.PROFILE['costs'], prepare_magic=tau),
                magic_supply=f'{mode}, cold single port, sticky retry at {pct}%, one state per site',
                t_transport='Single joint ZZ check with horizontal factory Z output and vertical or flipped data Z',
                transport_reservation='One step, entire path with data and factory. No transfer.',
                correction='Ideal |A>, X conjugation for dagger, X readout, conditional S or Sdg and Z before successor, zero extra delay assumed',
                ls_tau=None, L_max=None, length_penalty=0)


class Joint(m.MixedClock):
    def __init__(self, *args, tau, pct, tape, **kwargs):
        super().__init__(*args, **kwargs)
        self.spec = profile(tau, pct, self.mode)
        self.tau, self.pct, self.tape = tau, pct, tape
        self.count = {f: 0 for f in self.factories}
        self.pending_attempt = {}

    def prepare(self, factory):
        state = self.factories[factory]
        require(state['state']=='empty', 'inventory collision')
        end = self.now + self.tau
        owner = f'factory:{factory}:{self.now}'
        self.reserve([factory], self.now, end, owner, allow_factory=True)
        self.count[factory] += 1
        attempt = dict(action='prepare_magic', factory=factory, tiles=[factory], owner=owner,
                       start=self.now, end=end, attempt=self.count[factory])
        self.events.append(attempt)
        self.pending_attempt[factory] = attempt
        state.update(state='preparing', ready_at=end)  # next check, no knowledge of success

    def settle(self):
        due = [f for f,e in self.pending_attempt.items() if e['end']==self.now]
        super().settle()
        for f in due:
            e = self.pending_attempt.pop(f)
            e['success'] = accepted(self.tape, f, e['attempt'], self.pct)
            if not e['success']:
                self.factories[f].update(state='empty', ready_at=None)
                self.prepare(f)  # no decision observes transient ready status

    def request(self, ready, phase):
        # Same cold-demand accounting and nearest-site ordering as TileClock.
        ids = [i for i in ready if i in self.parents]
        stock = sum(s['state']!='empty' for s in self.factories.values())
        for i in ids[:max(0,len(ids)-stock)]:
            pos = self.mapping[self.program['operations'][self.source_ids[i]]['qubits'][0]]
            free = [f for f,s in self.factories.items() if s['state']=='empty'
                    and self.free(f, self.now, self.now+self.tau, 'new', allow_factory=True)]
            if free:
                w = self.width
                f = min(free, key=lambda x:(abs(x%w-pos%w)+abs(x//w-pos//w), x))
                self.prepare(f)
                self.orders.append(dict(trigger=phase, time=self.now, factory=f, requested=ids,
                                        owner=self.events[-1]['owner']))

    def launch(self, step):
        for i,qs,path in step:
            op = self.program['operations'][self.source_ids[i]]
            if op['name']=='cx':
                m.TileClock.launch(self, [(i,qs,path)])
                continue
            require(op['name'] in ('t','tdg') and list(qs)==op['qubits'], 'magic operand')
            require(len(path)>=2 and len(set(path))==len(path)
                    and all(b in self.neighbors(a) for a,b in zip(path,path[1:])), 'corridor')
            f = path[-1]
            require(f in self.factories and self.factories[f]['state']=='ready', 'missing state')
            require(path[0] in self.ports(qs[0],'Z') and path[-2] in self.neighbors(f,0),
                    'joint Z endpoints')
            require(not set(path[:-1]).intersection(self.mapping.values()), 'live patch')
            owner, end = f"source:{op['id']}", self.now+1
            tiles = [self.mapping[qs[0]], *path[:-1]]
            self.reserve(tiles,self.now,end,owner,qs,kind='joint_zz')
            self.reserve([f],self.now,end,owner,allow_factory=True)
            self.event(op['name'],self.now,end,tiles+[f],owner,source_id=op['id'],
                       native_path=path,magic_factory=f,magic_consumed=True,
                       correction='S' if op['name']=='t' else 'Sdg')
            self.factories[f].update(state='empty', ready_at=None)
            self.source(op,end)
        if self.mode=='overlap' and {self.source_ids[i] for i,_,_ in step}.intersection(self.parents.values()):
            self.request({i:self.program['routing_gates'][i] for i,p in self.parents.items()
                          if p in self.started and self.source_ids[i] not in self.started}, 'cx_launch')

    def record(self):
        t = super().record()
        t.update(profile=self.spec['id'], time_profile=self.spec, ls_tau=None, nanoseconds=None)
        return t


def jobs():
    for name in m.CASES:
        for tau,pct,n in (GRID if name=='3_17_13' else GRID[:1]):
            for tape in range(n):
                for mode in m.MODES[::(-1 if tape%2 else 1)]:
                    yield name,tau,pct,tape,mode


def plan():
    p = m.frozen(m.HERE)
    return dict(base='b23733304d32fe01001a81324e8cd4677eed842b', grid=GRID, jobs=list(jobs()),
        inputs={str(f.relative_to(m.ROOT)):sha(f.read_bytes()) for f in
                (Path(__file__),m.HERE/'protocol.json',m.HERE/'reader.py',m.HERE/'connectivity.py')},
        inherited={k:p[k] for k in ('cases','environment','seed','native_revision','native_parameters',
                                  'patched_router_sha256','max_steps','cpu_limit_seconds')},
        profiles=[profile(a,b,mode) for a,b,_ in GRID for mode in m.MODES],
        scope='Seen development. Same mapping, no caps on paths. No physical or noisy runs.',
        stop='One serial run per job, no rescue. Stop on first error, retain partial log, no partial scores.',
        metric='Full makespan paired W/T/L per tape, mean and nearest-rank p95 by mode. Warm wall median. No tuning.')


def run(out):
    require(binary(plan())==(HERE/'freeze.json').read_bytes(),'freeze')
    p = m.frozen(m.HERE)
    m.base.rig()
    native = m.load_router(m.base.UP,'review_up')
    router = m.load_router(m.base.WORK,'review_patch')
    controls = {}
    for name,folder in m.CASES.items():
        _,c = m.case(folder)
        for label,driver in [('original',native),('off',router)]:
            row = m.route(driver,c,p['seed'],False)
            require(all(m.base.graph.normalized(row[k])==m.reference(folder)[k] for k in m.UNIT),'unit')
            controls[name+'_'+label] = row
    with lzma.open(out,'xt',preset=6) as stream:
        print(json.dumps(controls),file=stream)
        for job in jobs():
            name,tau,pct,tape,mode = job
            path,c = m.case(m.CASES[name])
            guard = m.CPUBudget(p['cpu_limit_seconds'])
            # Serial scope only. Restore the frozen compiler's constructor immediately.
            try:
                with patch.object(m,'MixedClock',partial(Joint,tau=tau,pct=pct,tape=tape)):
                    row = m.compile_one(p,path,c,mode,router,guard)
            except Exception as exc:
                print(json.dumps(dict(job=job,error=str(exc),budget=guard.record())),file=stream)
                raise
            print(json.dumps(dict(job=job,row=row),separators=(',',':')),file=stream)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    run(parser.parse_args().output)
