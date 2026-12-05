"""Record every source output's physical-record availability; no latency guess."""
from pathlib import Path
import json
import stim
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent

def derive():
    raw=OUT/'artifacts/original_z';c=stim.Circuit((raw/'ideal.stim').read_text())
    readout=json.loads((raw/'original_readout.json').read_text())['readout']
    moments=[];t=0
    for inst in c.flattened():
        if inst.name=='TICK':t+=1
        elif inst.name in ('M','MX'):moments.extend([t]*len(inst.targets_copy()))
    events=[]
    for bit,rows in enumerate(readout['classical_record_rows']):
        if not rows or any(not 0<=i<len(moments) for i in rows):raise ValueError('Missing complete source output record dependencies')
        events.append(dict(source_classical_bit=bit,record_indices=rows,frame_offset=readout['frame_offsets'][bit],
            inputs_available_after_emitted_moment=max(moments[i] for i in rows)+1,
            terminal_classical_duration_seconds=None,terminal_classical_duration_emitted_moments=None))
    assert sorted(e['source_classical_bit'] for e in events)==list(range(5))
    return dict(source_outputs=events,quantum_emitted_makespan_moments=c.num_ticks+1,quantum_stim_ticks=c.num_ticks,
        total_device_return_latency_seconds=None,
        assumption='No source feedback. All5 terminal parity maps and dependencies retained; classical wall latency uncalibrated,not assumed0ns. Quantum emitted clock excludes that unknown terminal classical latency.',new_shots=0)

if __name__=='__main__':
    p=OUT/'readout_availability.json';p.write_text(json.dumps(derive(),indent=2)+'\n');print(p)
