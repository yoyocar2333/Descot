"""Prospective order policies on the native wisq driver, with no future route access."""
import json
import lzma
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'registered_feedback_2026-12-22'))
import paired as prior
from paired import ADDER, a, binary, h, m, require, rtl, sha, tr

BASE = '826fc33b9292363d15faf82aa25ae035c38c6c91'
PARENT = prior.HERE/'raw.jsonl.xz'
WORK = a.UP.parent/'wisq-online-issue-20261226'
FREEZE = HERE/'freeze.json'
POLICIES = {
    'demand': 'Unmodified demand at parent completion.',
    'overlap': 'Unmodified open batch at CX launch, including already running parents.',
    'batch': 'Suppress a launch batch if any represented parent is mid-CX. Keep all ready checks.',
    'fresh': 'At launch, cover only new CX children up to the total inventory shortfall. '
             'Choose nearest free port per new child in native source order. Stock is fungible.'
}


def select(policy, now, starts, stock):
    """starts = {routed T id: (parent start, end)} for outstanding, launched parents."""
    require(policy in ('batch', 'fresh') and stock >= 0, 'policy/stock')
    require(all(s <= now and e >= s for s, e in starts.values()), 'unlaunched parent')
    deficit = max(0, len(starts)-stock)
    if policy == 'batch':
        if any(s < now < e for s, e in starts.values()):
            return [], []
        ids = list(starts)
    else:
        ids = [i for i, (s, e) in starts.items() if s == now < e]
    return ids, ids[:deficit]


def native_job(job):
    return [*job[:-1], 'demand' if job[-1]=='demand' else 'overlap']


def profile(job):
    policy = job[-1]
    spec = prior.profile(native_job(job))
    if policy in ('demand','overlap'):
        return spec
    return dict(spec, id=spec['id']+'-strict-'+policy, issue=POLICIES[policy])


class Online(h.Registered):
    def request(self, ready, phase):
        if phase == 'ready':
            return super().request(ready, phase)
        require(phase == 'cx_launch', 'phase')
        # Joint.launch has already taken every T on the committed step.
        # Read only outstanding demand and its already started, unconditional parents.
        parents = {i:self.source_events[self.parents[i]] for i in ready}
        starts = {i:(p['start'], p['end']) for i,p in parents.items()}
        stock = sum(f['state'] != 'empty' for f in self.factories.values())
        ids, targets = select(self.policy, self.now, starts, stock)
        for i in targets:
            q, = self.program['operations'][self.source_ids[i]]['qubits']
            pos, w = self.mapping[q], self.width
            sites = [f for f,s in self.factories.items() if s['state']=='empty'
                     and self.free(f,self.now,self.now+self.tau,'new',allow_factory=True)]
            if not sites:
                break
            site = min(sites, key=lambda x:(abs(x%w-pos%w)+abs(x//w-pos//w),x))
            self.prepare(site)
            self.orders.append(dict(trigger=phase, time=self.now, factory=site, requested=ids,
                                    owner=self.events[-1]['owner']))


def clock(job, *args, mode, **kwargs):
    d, *setting = native_job(job)
    require(mode==setting[-1] and kwargs.get('delay',d)==d, 'clock contract')
    if job[-1] in ('demand','overlap'):
        return prior.clock(job,*args,mode=mode,**kwargs)
    c = Online([1,*setting],*args,mode=mode)
    c.policy = job[-1]
    c.spec = profile(job)
    return c


def design():
    plan = prior.design()
    require(binary(plan)==prior.FROZEN.read_bytes(), 'parent design')
    require(rtl.digest(PARENT)==m.read(prior.HERE/'summary.json')['raw_sha256'],'reference')
    sources = [HERE/f for f in ('online.py','test_online.py','check.py')]
    sources += [prior.FROZEN, PARENT, prior.HERE/'summary.json', m.ROOT/'requirements-lock.txt',
                m.base.OLD/'native.diff', m.ROOT/'reviews/peer_supply_2026-12-15/joint.py',
                m.ROOT/'ta_cost/model.py', h.vt.HERE/'verify_transfer.py']
    settings = [j[:-1] for j in plan['jobs'] if j[-1]=='demand']
    jobs = []
    for i, setting in enumerate(settings):
        arms = list(POLICIES)
        offset = i % len(arms)
        for arm in arms[offset:]+arms[:offset]:
            jobs.append([*setting,arm])
    return dict(base=BASE,files={str(f.relative_to(m.ROOT)):rtl.digest(f) for f in sources},
                inherited=plan['inherited'], budgets=plan['budgets'], fixed=plan['fixed'],
                axes=plan['axes'], jobs=jobs, policies=POLICIES,
                profile_sha256=[sha(binary(profile(j))) for j in jobs],
                primary='Strict fresh vs strict batch by feedback register. Four adder settings '
                        'are one development family. W/T/L/incomplete. Fewer Joint steps wins.',
                controls='Original and off must reproduce 5 references before timed search. '
                         'Require the 28 unmodified demand and overlap runs to match archived '
                         'paths, trials, supply and timelines. Count mid-CX orders, do not filter.',
                information='No lookups of archived steps, future paths, signs, or offline schedules '
                            'in the policy. No change to native winner, seed, paths, or concurrency. '
                            'No scoring ablation. Replay all trials and issue boundaries per member.',
                stop='Once per job. Keep failed rows, no rescue, no tuning. Compare complete pairs '
                     'only. Postcheck five-lane fit, never enforce a cap. Test four sign phases.',
                scope=plan['scope'], held_out=0, new_shots=0, mu=0)


def run(dest):
    plan = design()
    require(binary(plan)==FREEZE.read_bytes() and not dest.exists(),'freeze/output')
    p = plan['inherited']
    require(m.base.deps()==p['environment'],'lock')
    m.base.WORK = WORK
    m.base.rig()
    native, router = m.load_router(a.UP,'online_original'), m.load_router(WORK,'online_extension')
    data, _ = h.inputs()
    with TemporaryDirectory() as tmp, lzma.open(dest,'xt') as f:
        def save(item):
            print(json.dumps(item,separators=(',',':')),file=f,flush=True)
        save(dict(freeze_sha256=rtl.digest(FREEZE)))
        for name,(_,case,ref) in data.items():
            unit = [m.route(r,case,p['seed'],False) for r in (native,router)]
            save(dict(name=name,unit=unit))
            require(all(m.base.graph.normalized(x[k])==ref[k] for x in unit for k in m.UNIT),name)
            print(name,ref['schedule_sha256'],flush=True)
        m.base.lower(m.base.SRC)
        for job in plan['jobs']:
            d,name,board,style,mode = native_job(job)
            src,case,_ = data[board if name==ADDER else name]
            build = partial(clock,job)
            if name==ADDER:
                with patch.object(a,'Clock',build), patch.object(a,'lower',prior.fix.frontend):
                    row = a.compile_job(case,[board,style,mode],Path(tmp)/'expanded.qasm',router,p)
            else:
                with patch.object(tr,'Clock',build):
                    row = tr.compile_one(name,src,case,mode,d,router,p)
            save(dict(job=job,row=row))
            print(*job,row.get('error',row.get('timeline',{}).get('time_step')),
                  row.get('timing',{}).get('compile_wall_s'),flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['freeze']:
        m.write(FREEZE,binary(design()))
    else:
        run(Path(sys.argv[1]))
