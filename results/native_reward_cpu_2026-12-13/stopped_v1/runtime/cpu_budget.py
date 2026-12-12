"""Warm-stage CPU acceptance ceiling with POSIX profiling timer and checkpoints.

SIGPROF can be delivered late during a C call. The final process_time check is
therefore mandatory: an over-budget result is never accepted as a makespan.
This is not a promise of zero overshoot on interrupted/incomplete executions.
"""
from contextlib import contextmanager
import math,signal,threading,time


class CPUExceeded(RuntimeError):
    pass


class CPUBudget:
    def __init__(self,seconds,*,cpu_clock=time.process_time):
        if not math.isfinite(seconds) or seconds<=0:raise ValueError('Positive finite CPU budget required')
        self.limit=float(seconds);self.cpu_clock=cpu_clock;self.calls={};self.accepted=False;self.elapsed_cpu=None;self.elapsed_wall=None

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():raise RuntimeError('Main thread required')
        self.old_timer=signal.getitimer(signal.ITIMER_PROF)
        if self.old_timer!=(0.,0.):raise RuntimeError('Preserve an already-active profiling timer')
        if hasattr(signal,'pthread_sigmask') and signal.SIGPROF in signal.pthread_sigmask(signal.SIG_BLOCK,[]):
            raise RuntimeError('SIGPROF is blocked')
        self.old_handler=signal.getsignal(signal.SIGPROF)
        self.start_cpu=self.cpu_clock();self.start_wall=time.perf_counter()
        def expired(signum,frame):raise CPUExceeded('Profiling CPU deadline exceeded')
        try:
            signal.signal(signal.SIGPROF,expired);signal.setitimer(signal.ITIMER_PROF,self.limit)
        except BaseException:
            signal.signal(signal.SIGPROF,self.old_handler);raise
        return self

    def check(self,stage):
        self.calls[stage]=self.calls.get(stage,0)+1
        if self.cpu_clock()-self.start_cpu>=self.limit:raise CPUExceeded('CPU checkpoint exceeded: '+stage)

    def __exit__(self,typ,value,tb):
        signal.setitimer(signal.ITIMER_PROF,0)
        signal.signal(signal.SIGPROF,self.old_handler)
        self.elapsed_cpu=self.cpu_clock()-self.start_cpu;self.elapsed_wall=time.perf_counter()-self.start_wall
        self.accepted=typ is None and self.elapsed_cpu<=self.limit
        if typ is None and not self.accepted:raise CPUExceeded('Final CPU acceptance check exceeded')
        return False

    def record(self):
        return dict(limit_cpu_seconds=self.limit,consumed_cpu_seconds=self.elapsed_cpu,wall_seconds=self.elapsed_wall,
            accepted=self.accepted,checkpoint_calls=self.calls,timer='ITIMER_PROF/SIGPROF',
            acceptance='Complete outputs require final process_time<=limit. Interrupted overrun is retained,never accepted.',
            scope='Warm frontend+native search+model+ledger CPU; imports,setup,I/O,controls and independent qualification excluded')

    @contextmanager
    def checkpoints(self,router,clock):
        saved={name:getattr(router,name) for name in ('route_gate','try_order','best_realizable_set_found')}
        commit=clock.commit
        def wrap(name,fn):
            def checked(*args,**kwargs):
                self.check(name+':before');result=fn(*args,**kwargs);self.check(name+':after');return result
            return checked
        try:
            for name,fn in saved.items():setattr(router,name,wrap(name,fn))
            clock.commit=wrap('clock_commit',commit)
            yield
        finally:
            for name,fn in saved.items():setattr(router,name,fn)
            clock.commit=commit
