"""Noiseless full-basis qualification for native-path mixed-boundary circuits.

Known Clifford Pauli propagation, not a scheduling contribution or decoded-risk
model. Each physical circuit checks all baseline signed detector flows once.
"""
from itertools import product

import stim

from native_ft_timeline import parity_records
from public_clifford import patch_data, logical_circuit
from public_readout import classical_bits


def signatures(circuit,meta):
    n=meta['logical_qubits'];data=[set(patch_data(circuit,meta,q)) for q in range(n)]
    x=[0]*circuit.num_qubits;z=x.copy();records=[];inserted=False;fault_counts=[0]*n
    for inst in circuit.flattened():
        name=inst.name;targets=inst.targets_copy()
        if name in ('QUBIT_COORDS','DETECTOR','OBSERVABLE_INCLUDE','SHIFT_COORDS'):continue
        if name=='TICK':
            if not inserted:
                for q,sites in enumerate(data):
                    array=x if meta['input_bases'][q]=='z' else z
                    for site in sites:array[site]^=1<<q
                inserted=True
            continue
        if any(not t.is_qubit_target for t in targets):raise ValueError('Unsupported classical control')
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
            if any(inst.gate_args_copy()):raise ValueError('No noisy measurement qualification')
            for q,sites in enumerate(data):
                if name==('M' if meta['output_bases'][q]=='z' else 'MX') and sites<=set(qs):
                    fault_counts[q]+=1;array=x if meta['output_bases'][q]=='z' else z
                    for site in sites:array[site]^=1<<(n+q)
            records.extend(x[q] if name=='M' else z[q] for q in qs)
        else:raise ValueError('Unsupported physical gate: '+name)
    if not inserted or fault_counts!=[1]*n:raise ValueError('Missing/duplicate physical probe boundary')
    return records


def qualify(circuit,meta,program,target_generator=None):
    n=program['logical_qubits'];flows=meta['external_flows'];obs,dets=parity_records(circuit)
    t=stim.Tableau.from_circuit(logical_circuit(program,False));full=stim.Tableau.from_circuit(logical_circuit(program))
    relations=[]
    for f in flows:
        a=stim.PauliString(f[:n]);b=stim.PauliString(f[n:])
        if t(a)!=b:raise ValueError('Correlation differs from full H/CX unitary')
        frame=sum(meta['frame_x'][q] if axis=='Z' else meta['frame_z'][q] if axis=='X' else 0 for q,axis in enumerate(f[n:]))%2
        corrected=b.copy();corrected.sign=(-1)**frame
        if full(a)!=corrected:raise ValueError('Original X frame or phase differs')
        relations.append(dict(input=str(a),physical_output=str(b),original_output=str(corrected),frame_parity=frame))
    if not circuit.has_all_flows([stim.Flow(measurements=row) for row in obs+dets],unsigned=False):
        raise ValueError('Baseline signed physical detector/output flow mismatch')
    measured=signatures(circuit,meta)
    def xor(row):
        value=0
        for i in row:value^=measured[i]
        return value
    if any(xor(row) for row in dets):raise ValueError('Logical input/final fault causes detector flip')
    actual=[xor(row) for row in obs]
    expected=[sum(1<<q for q,p in enumerate(f[:n]) if p!='I')|sum(1<<(n+q) for q,p in enumerate(f[n:]) if p!='I') for f in flows]
    if actual!=expected:raise ValueError('Signed input or final physical fault response differs')
    target_span=None
    if target_generator is not None:
        for mask in range(1,1<<len(flows)):
            f=stim.PauliString(2*n)
            for i,row in enumerate(flows):
                if mask>>i&1:f*=stim.PauliString(row)
            if str(f)[1:].replace('_','I')==target_generator:target_span=[i for i in range(len(flows)) if mask>>i&1];break
        if target_span is None:raise ValueError('Conjugate generator absent from physical output span')
    outputs=[]
    if meta['input_bases']==meta['output_bases']=='z'*n:
        if len(obs)!=n:raise ValueError('Incomplete original readout basis')
        inverse=full.inverse()
        for bits in range(1<<n):
            values=[(bits&m).bit_count()%2 for m in actual];original=[None]*n
            for r in program['terminal_readout']:
                p=inverse.z_output(r['qubit']);axes=str(p)[1:]
                if set(axes)-{'_','Z'}:raise ValueError('Non-deterministic source output outside profile')
                m=sum(1<<q for q,a in enumerate(axes) if a=='Z')
                original[r['classical_bit']]=int(p.sign.real<0)^((m&bits).bit_count()%2)
            observed=classical_bits(meta,values)
            if observed!=original:raise ValueError('Original classical output differs')
            outputs.append(dict(input_mask=bits,original_classical_outputs=observed))
    return dict(all_baseline_flows_passed=True,detectors=len(dets),observable_flip_masks=actual,
        signed_input_combinations=1<<n,final_fault_channels=n,logical_relations=relations,
        original_outputs=outputs,target_generator=target_generator,observable_combination=target_span,
        baseline_flow_calls=1,false_accept_bound='Stim signed baseline:2^-256 per call; probe F2 propagation exact',
        nominal_distance=3,verified_fault_distance=None,new_shots=0,
        scope='Noiseless ideal/full-generator/physical-probe qualification. No noisy DEM, distance measurement, decoder or error-rate estimate.')
