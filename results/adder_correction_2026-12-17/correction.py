"""Opt-in Joint timing. Re-enter native search after feedback, never inspect outcomes."""
from functools import partial
import json
import lzma
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'public_adder_2026-12-16'
sys.path.insert(0,str(PARENT))
import public_adder as a
import run_fixed as fix
import verify_public as v
from public_adder import binary, m, require, sha

BASE = '3cec31f0a46b3a3c3e2eb00c398d852fd6a7e52d'
DELAYS = (0, 1, 2)
PAID = {'t':'s','tdg':'sdg'}
OLD = PARENT/'raw.jsonl.xz'


def profile(board, style, mode, delay):
    require(type(delay) is int and delay in DELAYS, 'unregistered delay')
    original = a.profile(board,style,mode)
    return dict(original, id=f"{original['id']}-padded-feedback-{delay}",
                feedback_delay=delay, controller='Uncontended fixed delay after ZZ and destructive X',
                correction='Ideal A, X for dagger. If ZZ=-1 apply S/Sdg, else pad. If X=-1 apply Z at slot end.',
                helper='One step after results, oldest eligible first then source ID, smallest free Z neighbor.',
                initialization_readout='Terminal outputs unchanged. Only internal injection feedback allowed.')


class Corrected(a.Clock):
    """The parent retains all paths, factory and orientation handling, and the native driver."""
    def __init__(self, *args, board, style, mode, delay, **kw):
        super().__init__(*args,board=board,style=style,mode=mode,**kw)
        self.spec = profile(board,style,mode,delay)
        self.awaiting = {}

    def source(self, op, end):
        # Joint.launch has reserved the endpoints and entire corridor for ZZ.
        super().source(op,end)
        if op['name'] in PAID:
            sid = op['id']
            require(self.pending.pop()==(end,sid,None) and end==self.now+1, 'joint end')
            e = self.events[-1]
            require(e['source_id']==sid and e['action']==op['name'], 'measurement')
            e.update(outputs=[f'zz:{sid}', f'x:{sid}'], readout=end,
                     results_at=end+self.spec['feedback_delay'])
            self.awaiting[sid] = e['results_at']
            # Keep the data live and locked, with no pending release during feedback.
            self.source_events[sid]['end'] = None

    def settle(self):
        super().settle()
        for sid,ready in sorted(self.awaiting.items(),key=lambda item:(item[1],item[0])):
            if ready>self.now:
                break
            s = self.source_events[sid]
            q, = s['qubits']
            owner, end = f'correction:{sid}', self.now+1
            helper = next((z for z in sorted(self.ports(q,'Z'))
                           if self.free(z,self.now,end,owner)),None)
            if helper is None:
                continue
            tiles = [self.mapping[q],helper]
            self.reserve(tiles,self.now,end,owner,[q],kind='feedback_slot')
            self.event(PAID[s['name']],self.now,end,tiles,owner,qubits=[q],parent=sid,
                       helper=helper,available=ready,guard=[f'zz:{sid}',1],otherwise='pad')
            self.event('z',end,end,[self.mapping[q]],f'frame:{sid}',qubits=[q],parent=sid,
                       guard=[f'x:{sid}',1],otherwise='identity')
            s['end'] = end
            self.pending.append((end,sid,None))
            del self.awaiting[sid]

    def future(self):
        return bool(self.awaiting) or super().future()


def plan():
    p = a.plan()
    require(binary(p)==(PARENT/'freeze.json').read_bytes(), 'parent freeze')
    parent = m.read(PARENT/'summary.json')
    require(sha(OLD.read_bytes())==parent['raw_sha256'], 'parent archive')
    files = [Path(__file__), PARENT/'summary.json', PARENT/'freeze.json', Path(fix.__file__),
             Path(v.__file__), Path(v.previous.__file__), Path(v.previous.reader.__file__)]
    jobs = [[d,*j] for d in DELAYS for j in (p['jobs'] if d!=1 else reversed(p['jobs']))]
    return dict(base=BASE, files={str(f.relative_to(m.ROOT)):sha(f.read_bytes()) for f in files},
        source_sha256=p['source_sha256'], program_sha256=p['program_sha256'],
        placements={k:t['placement_sha256'] for k,t in parent['mapping'].items()},
        inherited=p['inherited'], cpu_seconds=a.CPU, jobs=jobs,
        profile_sha256=[sha(binary(profile(b,s,t,d))) for d,b,s,t in jobs],
        controls='Original and patched-off vs saved unit schedules, both boards plus 3_17_13. Replay all 8 archived instantaneous-correction compiles.',
        primary='Per layout and initial orientation: CX-launch vs demand, padded correction with zero controller delay. One development source. No change to ranking.',
        diagnostic='One and two extra model steps as sensitivity only. Also report checker vs uniform. Retain all wins, ties, losses, rejections. No seed rescue.',
        acceptance='One serial warm native compile per job. Prior clock and process CPU limits, no path cap, complete outputs only. Reject unverifiable plans. No reruns.',
        scope='No physical timing conversion, calibration, sampling, held-out or claim of equal realized CPU or identical trial pools.',
        mu=0,new_shots=0)


def controls(program, placements):
    """Reproduce actual paths and search counts before enabling the clock."""
    m.base.WORK = a.UP.parent/'wisq-adder-correction-20261217'
    m.base.rig()
    native = m.load_router(a.UP,'paid_original')
    patched = m.load_router(m.base.WORK,'paid_patched')
    with lzma.open(OLD,'rt') as f:
        prefix = [json.loads(next(f)) for _ in range(7)]
    cases = {b:dict(program=program,mapping=x['mapping'],architecture=x['architecture'])
             for b,x in placements.items()}
    check = dict(cases)
    check['3_17_13'] = m.case(m.AUTHOR)[1]
    rows = {}
    for i,(key,case) in enumerate(check.items()):
        ref = prefix[2*i+2][0] if key in cases else m.reference(m.AUTHOR)
        pair = [m.route(r,case,1,False) for r in (native,patched)]
        require(all(m.base.graph.normalized(x[k])==ref[k] for k in m.UNIT for x in pair),'unit hash')
        rows[key] = pair
    return cases,patched,rows


def run(path):
    require(not path.exists(),'use a new output')
    p = plan()
    require(binary(p)==(HERE/'freeze.json').read_bytes(),'settings')
    prog,_,placements,_,_ = v.read(OLD)
    cases,router,unit = controls(prog,placements)
    require(binary(v.evaluate(OLD))==(PARENT/'summary.json').read_bytes(),'old Joint replay')
    with TemporaryDirectory() as tmp, lzma.open(path,'xt') as out:
        def save(x):
            print(json.dumps(x,separators=(',',':')),file=out,flush=True)
        save(dict(freeze_sha256=sha(binary(p)),unit=unit))
        for d,b,s,t in p['jobs']:
            with patch.object(a,'Clock',partial(Corrected,delay=d)), patch.object(a,'lower',fix.frontend):
                r = a.compile_job(cases[b],[b,s,t],Path(tmp)/'expanded.qasm',router,p['inherited'])
            save(dict(job=[d,b,s,t],row=r))
            print(d,b,s,t,r.get('error',r.get('timeline',{}).get('time_step')),
                  r.get('timing',{}).get('compile_wall_s'),flush=True)


if __name__=='__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(HERE/'freeze.json',binary(plan()))
    else:
        run(Path(sys.argv[1]))
