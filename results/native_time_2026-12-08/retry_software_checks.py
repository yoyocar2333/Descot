"""Run unchanged regression tests, accounting software-only sampler calls."""
from collections import Counter
import json
from pathlib import Path
import sys
import time
import stim
import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
counts=Counter()


class Sampler:
    def __init__(self,original,noisy):self.original=original;self.noisy=noisy
    def __getattr__(self,key):return getattr(self.original,key)
    def sample(self,*args,**kwargs):
        n=kwargs.get('shots',args[0] if args else 0)
        counts['sample_calls']+=1
        counts['stochastic_noise_test_shots' if self.noisy else 'p0_or_deterministic_test_shots']+=n
        return self.original.sample(*args,**kwargs)


originals={}
for name in ('compile_sampler','compile_detector_sampler'):
    original=getattr(stim.Circuit,name);originals[name]=original
    def wrap(circuit,*args,_name=name,_original=original,**kwargs):
        counts[_name+'_calls']+=1
        noisy=any(any(0<p<1 for p in inst.gate_args_copy()) and inst.name in {'M','MX','R','RX','X_ERROR','Y_ERROR','Z_ERROR','DEPOLARIZE1','DEPOLARIZE2','PAULI_CHANNEL_1','PAULI_CHANNEL_2','CORRELATED_ERROR','ELSE_CORRELATED_ERROR'} for inst in circuit.flattened())
        return Sampler(_original(circuit,*args,**kwargs),noisy)
    setattr(stim.Circuit,name,wrap)
began=time.perf_counter()
try:code=pytest.main(['tests','-q','--last-failed'])
finally:
    for name,original in originals.items():setattr(stim.Circuit,name,original)
elapsed=time.perf_counter()-began
(Path(__file__).parent/'software_retry.json').write_text(json.dumps(dict(exit_code=code,elapsed_seconds=elapsed,
    software_sampler_accounting=dict(counts),research_new_shots=0,
    scope='Existing software fixtures only, counted separately from frozen research. No new noise/DEM cost or pilot.'),indent=2)+'\n')
sys.exit(code)
