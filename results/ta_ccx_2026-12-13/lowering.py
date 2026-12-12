"""Lossless bounded CCX macro lowering for complete terminal-readout programs.

Qiskit's pinned standard CCX definition is reused; no optimization or routing.
Barriers on all three macro wires preserve original atomic source dependencies.
"""
from collections import Counter
from pathlib import Path
import json
import numpy as np
from qiskit import QuantumCircuit,qasm2
from qiskit.quantum_info import Operator
from native_trace import sha
from run_public_audit import inspect_qasm

ALLOWED={'h','x','y','z','s','sdg','t','tdg','id','cx','measure','barrier'}


def lower_text(text):
    source=qasm2.loads(text,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    if not 2<=source.num_qubits<=6 or source.num_clbits!=source.num_qubits:
        raise ValueError('Bounded complete profile requires2..6 wires and equally many classical bits')
    target=QuantumCircuit(*source.qregs,*source.cregs);mapping=[];measured={};definitions=[]
    for i,inst in enumerate(source.data):
        name=inst.operation.name;qs=[source.find_bit(q).index for q in inst.qubits]
        if name not in ALLOWED|{'ccx'} or inst.operation.params:
            raise ValueError('Unsupported complete instruction retained/rejected: '+name)
        if name!='barrier' and set(qs)&set(measured.values()):raise ValueError('Mid-circuit reuse/readout unsupported')
        start=len(target.data)
        if name=='ccx':
            definition=inst.operation.definition
            if set(definition.count_ops())-{'h','cx','t','tdg'}:raise ValueError('Pinned CCX definition changed')
            target.barrier(*inst.qubits)
            for child in definition.data:
                args=[inst.qubits[definition.find_bit(q).index] for q in child.qubits]
                target.append(child.operation,args)
            target.barrier(*inst.qubits)
            a=np.asarray(Operator(inst.operation).data);b=np.asarray(Operator(definition).data)
            error=float(np.max(np.abs(a-b)))
            if error>1e-12:raise ValueError('CCX full complex operator differs')
            definitions.append(dict(source_id=i,operation_counts=dict(definition.count_ops()),
                qasm2=qasm2.dumps(definition),arbitrary_input_operator_error=error,
                original_matrix_sha256=sha(a.astype('<c16').tobytes()),definition_matrix_sha256=sha(b.astype('<c16').tobytes())))
        else:
            target.append(inst.operation,inst.qubits,inst.clbits)
        if name=='measure':
            c=source.find_bit(inst.clbits[0]).index
            if c in measured or qs[0] in measured.values():raise ValueError('Readout not bijective')
            measured[c]=qs[0]
        mapping.append(dict(original_id=i,name=name,qubits=qs,clbits=[source.find_bit(c).index for c in inst.clbits],
            lowered_ids=list(range(start,len(target.data))),implementation='Pinned Qiskit CCX definition with entry/exit barriers' if name=='ccx' else 'unchanged'))
    if sorted(measured)!=list(range(source.num_qubits)) or sorted(measured.values())!=list(range(source.num_qubits)):
        raise ValueError('Require every original terminal output exactly once')
    if not definitions:raise ValueError('This extension requires a complete CCX source')
    metadata=dict(schema='complete_ccx_macro_v1',source_sha256=sha(text.encode()),original_instructions=len(source.data),
        lowered_instructions=len(target.data),declared_qubits=source.num_qubits,classical_bits=source.num_clbits,
        original_counts=dict(source.count_ops()),lowered_counts=dict(target.count_ops()),source_map=mapping,
        ccx_definitions=definitions,readout_map=[dict(clbit=c,qubit=q) for c,q in sorted(measured.items())],
        semantic_policy='Exact standard gate decomposition; no cancellation/approximation/gate deletion. Macro barriers preserve original full-source dependencies.',
        physical_qualified=False)
    return qasm2.dumps(target)+'\n',metadata


def lower(path):
    data=Path(path).read_bytes();text,meta=lower_text(data.decode());meta['source_sha256']=sha(data)
    return text,meta


def logical_certificate(source_path,lowered_path,program,timeline,metadata):
    n=program['logical_qubits'];source=qasm2.load(source_path,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    lowered=qasm2.load(lowered_path,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    original=np.asarray(Operator(source.remove_final_measurements(inplace=False)).data)
    micro=np.asarray(Operator(lowered.remove_final_measurements(inplace=False)).data)
    emitted=QuantumCircuit(n);seen=set();by_id={}
    for ordinal,event in sorted(enumerate(timeline['events']),key=lambda pair:(pair[1]['start'],pair[0])):
        sid=event.get('source_id')
        if sid is None:continue
        if event['action']=='move' and program['operations'][sid]['name'] in {'t','tdg'} and 'magic_factory' in event:
            continue  # Transport micro-events retain their owner but are not duplicate logical T gates.
        if sid in seen:raise ValueError('Duplicate source event')
        seen.add(sid);op=program['operations'][sid];by_id[sid]=event
        if event['action']!=op['name']:raise ValueError('Source gate substituted')
        if op['name']=='measure':
            if event['clbits']!=op['clbits']:raise ValueError('Original output destination changed')
        elif op['name']!='barrier':getattr(emitted,op['name'])(*op['qubits'])
    if seen!=set(range(len(program['operations']))):raise ValueError('Missing source event')
    actual=np.asarray(Operator(emitted).data)
    errors=[float(np.max(np.abs(x-original))) for x in (micro,actual)]
    if max(errors)>1e-12:raise ValueError('Complete arbitrary-input source operator differs')
    source_audit=inspect_qasm(source_path);macro_events=[];ends={}
    for row in metadata['source_map']:
        children=[by_id[i] for i in row['lowered_ids']]
        start=min(e['start'] for e in children);end=max(e['end'] for e in children)
        op=source_audit['operations'][row['original_id']]
        if any(ends[p]>start for p in op['predecessors']):raise ValueError('Original atomic macro dependency violated')
        ends[row['original_id']]=end
        macro_events.append(dict(**row,start=start,end=end,predecessors=op['predecessors']))
    reads=metadata['readout_map'];effects=[];probabilities=[]
    for output in range(1<<n):
        raw=sum((output>>r['clbit']&1)<<r['qubit'] for r in reads)
        left=np.outer(original[raw,:].conj(),original[raw,:]);right=np.outer(actual[raw,:].conj(),actual[raw,:])
        error=float(np.max(np.abs(left-right)))
        if error>1e-12:raise ValueError('Complete output POVM differs')
        effects.append(dict(output=output,source_effect_sha256=sha(left.astype('<c16').tobytes()),emitted_effect_sha256=sha(right.astype('<c16').tobytes()),max_error=error))
        probabilities.append(dict(bits_c0_first=''.join(str(output>>c&1) for c in range(n)),probability=float(abs(original[raw,0])**2)))
    if abs(sum(p['probability'] for p in probabilities)-1)>1e-12:raise ValueError('Full output distribution not normalized')
    live={r['qubit'] for r in timeline['data_lifetimes']}
    if live!=set(range(n)):raise ValueError('Declared spectator wire removed')
    certificate=dict(original_operations=len(source.data),lowered_operations=len(seen),declared_qubits=n,classical_outputs=n,
        arbitrary_input_matrix_shape=list(original.shape),lowered_operator_error=errors[0],scheduled_operator_error=errors[1],
        original_matrix_sha256=sha(original.astype('<c16').tobytes()),lowered_matrix_sha256=sha(micro.astype('<c16').tobytes()),
        scheduled_matrix_sha256=sha(actual.astype('<c16').tobytes()),full_output_povm_effects=effects,
        zero_input_joint_output_probabilities=probabilities,macro_events=macro_events,
        spectator_qubits=[q for q in range(n) if not any(q in o['qubits'] and o['name'] not in {'measure','barrier'} for o in source_audit['operations'])],
        physical_ideal_sha256=None,new_shots=0,mu=0,
        scope='Full logical source and TA event semantics only; no encoded T/injection/correction or physical decoded performance qualification.')
    return certificate,dict(original=original,lowered=micro,scheduled=actual)
