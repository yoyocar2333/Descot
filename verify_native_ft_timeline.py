"""Replay the archived FT timeline without routing, compilation or sampling.

Check baseline flows once, then propagate all8 declared Pauli probes together
over F2. This known Clifford-frame algebra avoids repeating3676 detector checks
for every input. The original slow20-call validator remains available.
"""
import json
from pathlib import Path
import zipfile

import stim

from native_trace import ROOT, sha, load_router, ledger
from run_native_ft_timeline import OUT, REFERENCE, IDEAL, frozen
from run_original_objective import complete_source, trace_source
from native_ft_timeline import lower_native_order, compiler_timeline, parity_records
from public_clifford import graph_program, patch_data, logical_circuit
from public_readout import classical_bits


def pauli_signatures(circuit, inputs, final_faults):
    """XOR masks for actual measurement flips, including resets; fail closed.

    inputs: physical-qubit sets injected with X immediately before first TICK.
    final_faults: sets injected with X before their unique common Z readout.
    This profile has no classical-control gates; none may be silently ignored.
    """
    x=[0]*circuit.num_qubits;z=x.copy();records=[];inserted=False
    final_counts=[0]*len(final_faults)
    for inst in circuit.flattened():
        name=inst.name;targets=inst.targets_copy()
        if name in ('QUBIT_COORDS','DETECTOR','OBSERVABLE_INCLUDE','SHIFT_COORDS'):continue
        if name=='TICK':
            if not inserted:
                for bit,sites in enumerate(inputs):
                    for q in sites:x[q]^=1<<bit
                inserted=True
            continue
        if any(not t.is_qubit_target for t in targets):raise ValueError('Unsupported classical/Pauli control')
        qs=[t.value for t in targets]
        if name in ('R','RX'):
            for q in qs:x[q]=z[q]=0
        elif name=='H':
            for q in qs:x[q],z[q]=z[q],x[q]
        elif name in ('CX','CZ'):
            for c,t in zip(qs[::2],qs[1::2]):
                if name=='CX':x[t]^=x[c];z[c]^=z[t]
                else:z[t]^=x[c];z[c]^=x[t]
        elif name in ('M','MX'):
            if inst.gate_args_copy() and any(inst.gate_args_copy()):raise ValueError('No noisy measurements')
            if name=='M':
                for bit,sites in enumerate(final_faults,len(inputs)):
                    if sites<=set(qs):
                        final_counts[bit-len(inputs)]+=1
                        for q in sites:x[q]^=1<<bit
            records.extend((x[q] if name=='M' else z[q]) for q in qs)
        else:raise ValueError('Unsupported physical gate in exact Pauli replay: '+name)
    if not inserted or any(c!=1 for c in final_counts):raise ValueError('Missing or duplicate probe boundary')
    return records


def fast_flows(circuit,meta,program):
    obs,dets=parity_records(circuit);n=program['logical_qubits']
    # The only probabilistic verification call: signed baseline detectors/output.
    assert circuit.has_all_flows([stim.Flow(measurements=r) for r in obs+dets],unsigned=False)
    data=[set(patch_data(circuit,meta,q)) for q in range(n)]
    signatures=pauli_signatures(circuit,data,data)
    def parity(row):
        mask=0
        for i in row:mask^=signatures[i]
        return mask
    assert all(parity(row)==0 for row in dets)
    actual=[parity(row) for row in obs]
    expected=[sum((1<<q) for q,p in enumerate(f[:n]) if p!='I') |
              sum((1<<(n+q)) for q,p in enumerate(f[n:]) if p!='I') for f in meta['external_flows']]
    assert actual==expected
    inverse=stim.Tableau.from_circuit(logical_circuit(program)).inverse()
    for bits in range(1<<n):
        values=[(mask&bits).bit_count()%2 for mask in actual]
        original=[None]*n
        for r in program['terminal_readout']:
            p=inverse.z_output(r['qubit']);axes=str(p)[1:]
            assert not set(axes)-{'_','Z'}
            mask=sum(1<<q for q,a in enumerate(axes) if a=='Z')
            original[r['classical_bit']]=int(p.sign.real<0)^((mask&bits).bit_count()%2)
        assert classical_bits(meta,values)==original
    return dict(probe_channels=2*n,detector_masks_all_zero=True,observable_flip_masks=actual,
        original_classical_inputs=1<<n,baseline_flow_calls=1,
        baseline_false_accept_bound='2^-256 per Stim documentation; probe propagation is exact F2 algebra',
        new_routes=0,new_physical_compilations=0,new_shots=0)


def verify(out=OUT):
    p=frozen(out);raw=out/'artifacts';archive=ROOT/'archives'/(out.name+'.zip')
    manifest=json.loads((ROOT/'archives/manifest.json').read_text())[archive.name]
    assert sha(archive.read_bytes())==manifest['sha256']
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            assert '..' not in Path(name).parts and (ROOT/name).is_relative_to(raw)
            dest=ROOT/name;dest.parent.mkdir(parents=True,exist_ok=True)
            content=z.read(name)
            if dest.exists():assert dest.read_bytes()==content
            else:dest.write_bytes(content)
    hashes=json.loads((out/'artifact_hashes.json').read_text())
    assert set(hashes)=={str(f.relative_to(raw)) for f in raw.rglob('*') if f.is_file()}
    for f,h in hashes.items():assert sha((raw/f).read_bytes())==h,f
    replay=json.loads((out/'replay_protocol.json').read_text())
    for f,h in replay['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    case=json.loads((raw/'input.json').read_text());program=complete_source(ROOT/p['source'])
    assert case['program']==program
    native=json.loads((raw/'native.json').read_text());steps=native['steps']
    assert sha(json.dumps(steps).encode())==native['schedule_sha256']
    router=load_router(ROOT.parent/'external/wisq','native_ft_fast_replay')
    assert ledger(router,program,case['architecture'],case['mapping'],steps,native['observed'])==json.loads((raw/'native_ledger.json').read_text())
    assert trace_source(program,steps)==json.loads((raw/'source_trace.json').read_text())
    plan,envelopes=lower_native_order(program,case['architecture'],case['mapping'],steps)
    assert plan==json.loads((raw/'plan.json').read_text()) and envelopes==json.loads((raw/'envelopes.json').read_text())
    graph,_,_=graph_program(program,plan);meta=json.loads((raw/'meta.json').read_text())
    circuit=stim.Circuit((raw/'ideal.stim').read_text())
    chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (raw/'slices').glob('*.stim')}
    timeline=compiler_timeline(program,plan,graph,meta,circuit,chunks)
    assert timeline==json.loads((raw/'timeline.json').read_text())
    with zipfile.ZipFile(REFERENCE) as z:assert circuit==stim.Circuit(z.read(IDEAL).decode())
    summary=json.loads((out/'summary.json').read_text())
    assert summary['metrics']==timeline['metrics'] and summary['ideal_sha256']==sha(str(circuit).encode())
    assert summary['new_shots']==summary['mu']==summary['new_noisy_compilations']==0
    old=json.loads((raw/'flows.json').read_text())
    assert old['all_signed_inputs_passed'] and len(old['inputs'])==16 and len(old['final_physical_faults'])==4
    journal=[json.loads(s) for s in (out/'journal.jsonl').read_text().splitlines()]
    assert [(r['stage'],r['status']) for r in journal]==[('native_route','start'),('native_route','complete'),('physical_compile','start'),('physical_compile','complete'),('qualification','complete')]
    result=fast_flows(circuit,meta,program)
    print('PASS: full32-source native-group FT timeline, exact qualified ideal,16 signed inputs/4 original outputs/4 faults; all raw hashes. Replay0 routes/0 physical compilations/0 new shots.')
    print(json.dumps(result))
    return result


if __name__=='__main__':verify()
