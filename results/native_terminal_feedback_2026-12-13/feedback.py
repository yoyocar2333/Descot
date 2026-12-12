"""Bounded complete terminal-X feedback composition; known Pauli readout deferral.

The original hybrid program is never identified with the quantum component.
Controller inputs are decoded logical measurement bits, not physical M records.
"""
from collections import Counter
from pathlib import Path
import json
import numpy as np
from qiskit import QuantumCircuit, qasm2
from qiskit.quantum_info import Operator
from qiskit.converters import circuit_to_dag
from native_trace import sha


def parse_text(text):
    source = qasm2.loads(text, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    if not 2 <= source.num_qubits <= 6 or source.num_clbits != source.num_qubits:
        raise ValueError('Require2..6 declared wires and equally many original outputs')
    full = QuantumCircuit(*source.qregs, *source.cregs)
    macro_map = []
    for original_id, inst in enumerate(source.data):
        start = len(full.data)
        if inst.operation.name == 'syndrome':
            definition = inst.operation.definition
            for child in definition.data:
                if child.operation.name != 'cx' or child.clbits:
                    raise ValueError('Only explicit CX syndrome macro is supported')
                args = [inst.qubits[definition.find_bit(q).index] for q in child.qubits]
                full.append(child.operation, args)
        else:
            full.append(inst.operation, inst.qubits, inst.clbits)
        macro_map.append(dict(original_id=original_id, name=inst.operation.name,
                              expanded_ids=list(range(start, len(full.data)))))
    dag = circuit_to_dag(full)
    nodes = dag.op_nodes(); ids = {node._node_id: i for i, node in enumerate(nodes)}
    # Qiskit DAG node insertion IDs identify source-order instructions; never
    # take a topological ordering that can move independent final measurements.
    if [n.op.name for n in nodes] != [i.operation.name for i in full.data]:
        raise ValueError('DAG insertion/source order differs')
    operations = []
    for i, inst in enumerate(full.data):
        preds = sorted(ids[p._node_id] for p in dag.predecessors(nodes[i]) if p._node_id in ids)
        operations.append(dict(id=i, name=inst.operation.name,
            qubits=[full.find_bit(q).index for q in inst.qubits],
            clbits=[full.find_bit(c).index for c in inst.clbits], predecessors=preds))
    # Preserve original macro-level dependencies as well as expanded ones.
    original_dag = circuit_to_dag(source); original_nodes = original_dag.op_nodes()
    original_ids = {n._node_id: i for i,n in enumerate(original_nodes)}
    for i,node in enumerate(original_nodes):
        first = macro_map[i]['expanded_ids'][0]
        for pred in original_dag.predecessors(node):
            if pred._node_id in original_ids:
                operations[first]['predecessors'].append(macro_map[original_ids[pred._node_id]]['expanded_ids'][-1])
        operations[first]['predecessors'] = sorted(set(operations[first]['predecessors']))
    measured = {}; guards = []; readout_started = False
    component = QuantumCircuit(*source.qregs, *source.cregs)
    for i, (inst, op) in enumerate(zip(full.data, operations)):
        name = op['name']
        if name == 'if_else':
            condition = inst.operation.condition
            if len(inst.operation.blocks) != 1 or not isinstance(condition, tuple):
                raise ValueError('Require one-branch register equality feedback')
            register, value = condition
            try: bits = [full.find_bit(c).index for c in register]
            except TypeError: raise ValueError('Require whole-register little-endian condition') from None
            body = inst.operation.blocks[0]
            if len(body.data) != 1 or body.data[0].operation.name != 'x' or len(op['qubits']) != 1:
                raise ValueError('Only terminal conditional X is implemented')
            if not readout_started or any(c not in measured for c in bits) or op['qubits'][0] in [v[0] for v in measured.values()]:
                raise ValueError('Feedback lacks prior syndrome readout or follows target readout')
            if not 0 <= value < 1 << len(bits): raise ValueError('Condition exceeds register')
            guard = dict(source_id=i, condition_clbits_lsb_first=bits, equals=int(value),
                         target_qubit=op['qubits'][0], body='x',
                         measurement_predecessors=[measured[c][1] for c in bits])
            guards.append(guard); op['guard'] = guard
            op['predecessors'] = sorted(set(op['predecessors'] + guard['measurement_predecessors']))
            op['implementation'] = 'terminal classical X frame / output XOR'
            op['component_id'] = None
        else:
            if name not in {'x','cx','measure','barrier'}:
                raise ValueError('Unsupported source gate retained and rejected: '+name)
            if readout_started and name not in {'measure','barrier'}:
                raise ValueError('Nonterminal quantum evolution after measurement')
            if name == 'measure':
                readout_started = True
                q,c = op['qubits'][0],op['clbits'][0]
                if c in measured or q in [v[0] for v in measured.values()]:
                    raise ValueError('Readout must be bijective and single-assignment')
                measured[c] = (q,i)
            op['component_id'] = len(component.data)
            component.append(inst.operation, inst.qubits, inst.clbits)
    n=source.num_qubits
    if sorted(measured) != list(range(n)) or sorted(q for q,_ in measured.values()) != list(range(n)) or not guards:
        raise ValueError('Require all original output bits and explicit terminal feedback')
    ir=dict(schema='terminal_pauli_hybrid_v1',source_sha256=sha(text.encode()),logical_qubits=n,classical_bits=n,
        original_instructions=len(source.data),expanded_instructions=len(full.data),macro_map=macro_map,
        operations=operations,guards=guards,operation_counts=dict(Counter(o['name'] for o in operations)),
        readout=[dict(classical_bit=c,qubit=q,source_id=i) for c,(q,i) in sorted(measured.items())],
        quantum_component_instructions=len(component.data),
        controller_input='all decoded logical component Z readouts in qubit-index order, including source X frame',
        assumption='reliable classical register equality/XOR; classical hardware latency not specified',
        full_hybrid_makespan=None)
    return ir, qasm2.dumps(component)+'\n'


def load(path):
    # Preserve original CRLF bytes in source identity, independent of parser text.
    data=Path(path).read_bytes(); ir,component=parse_text(data.decode())
    ir['source_sha256']=sha(data)
    return ir,component


def controller(ir, decoded_qubit_bits):
    n=ir['logical_qubits']
    if len(decoded_qubit_bits)!=n or any(type(b) is not int or b not in (0,1) for b in decoded_qubit_bits):
        raise ValueError('Require every decoded logical input bit')
    values=[None]*n; frame=[0]*n
    for op in ir['operations']:
        if op['name']=='if_else':
            g=op['guard']; bits=g['condition_clbits_lsb_first']
            if any(values[c] is None for c in bits):raise ValueError('Missing classical dependency')
            if sum(values[c]<<j for j,c in enumerate(bits))==g['equals']:frame[g['target_qubit']]^=1
        elif op['name']=='measure':
            q,c=op['qubits'][0],op['clbits'][0];values[c]=decoded_qubit_bits[q]^frame[q]
    return values


def _matrix(n,name,qs):
    qc=QuantumCircuit(n)
    if name=='x':qc.x(qs[0])
    elif name=='cx':qc.cx(*qs)
    else:raise ValueError(name)
    return np.asarray(Operator(qc).data,dtype=complex)


def qualify_povm(ir, component_text):
    """Independent original branch Kraus vs component unitary+controller, all32 effects.

    Equality of full POVM effects establishes every joint output probability for
    arbitrary input density matrices; no Monte Carlo or chosen input substitute.
    """
    n=ir['logical_qubits'];dim=1<<n;identity=np.eye(dim,dtype=complex)
    component=qasm2.loads(component_text,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    quantum=component.remove_final_measurements(inplace=False)
    unitary=np.asarray(Operator(quantum).data)
    # This bounded profile has no evolution after measurement. Reconstruct the
    # unconditional operator independently from original instructions as a check.
    gates={o['id']:_matrix(n,o['name'],o['qubits']) for o in ir['operations'] if o['name'] in {'x','cx'}}
    effects={};table=[]
    for raw in range(dim):
        bits=[raw>>q&1 for q in range(n)];out=controller(ir,bits)
        output=sum(b<<c for c,b in enumerate(out))
        if output in effects:raise ValueError('Controller not bijective over complete outputs')
        ket=np.zeros(dim);ket[raw]=1
        effect=unitary.conj().T@np.outer(ket,ket)@unitary
        effects[output]=effect
        table.append(dict(decoded_logical_bits=bits,original_classical_bits=out))
    worst=0.;total=np.zeros((dim,dim),dtype=complex);checks=[]
    for output in range(dim):
        values=[0]*n;K=identity.copy()
        for op in ir['operations']:
            name=op['name']
            if name in {'x','cx'}:K=gates[op['id']]@K
            elif name=='measure':
                q,c=op['qubits'][0],op['clbits'][0];v=output>>c&1
                projector=np.diag([int((j>>q&1)==v) for j in range(dim)])
                K=projector@K;values[c]=v
            elif name=='if_else':
                g=op['guard'];value=sum(values[c]<<j for j,c in enumerate(g['condition_clbits_lsb_first']))
                if value==g['equals']:K=_matrix(n,'x',[g['target_qubit']])@K
        E=K.conj().T@K;err=float(np.max(np.abs(E-effects[output])))
        if err>0:raise ValueError('Full source/component controller POVM differs')
        total+=E;worst=max(worst,err)
        checks.append(dict(output=output,effect_sha256=sha(E.astype('<c16').tobytes()),rank=int(np.linalg.matrix_rank(E)),max_error=err))
    if not np.array_equal(total,identity):raise ValueError('POVM not complete')
    # Complete-output bijection preserves any-error event for every raw/ideal pair.
    mapped=[sum(b<<c for c,b in enumerate(row['original_classical_bits'])) for row in table]
    pairs=sum((a!=b)==(mapped[a]!=mapped[b]) for a in range(dim) for b in range(dim))
    if pairs!=dim*dim:raise ValueError('Full-output any-error equivalence failed')
    return dict(complete_joint_outputs=dim,matrix_shape=[dim,dim],effects=checks,controller_truth_table=table,
        worst_effect_error=worst,identity_resolution=True,arbitrary_input_density_matrix=True,
        complete_output_bijection=True,any_error_pair_checks=pairs,new_shots=0,
        scope='Joint classical instrument POVM only; terminal quantum output is measured. Reliable classical controller assumed; no general feedback, latency or error-rate improvement.')


def hybrid_ledger(ir,timeline):
    quantum={e['id']:e for e in timeline['events']};events=[]
    for op in ir['operations']:
        cid=op['component_id']
        if cid is None:
            record=dict(implementation=op['implementation'],quantum_component_id=None,
                prerequisite_source_ids=op['predecessors'],start_moment=None,end_moment=None,
                classical_latency=None,guard=op['guard'])
        else:
            e=quantum[cid]
            record=dict(implementation=e['implementation'],quantum_component_id=cid,
                component_start_moment=e['start_moment'],component_end_moment=e['end_moment'],
                source_output_materialization_moment=None if op['name']=='measure' else e['end_moment'])
        events.append(dict(source_id=op['id'],name=op['name'],qubits=op['qubits'],clbits=op['clbits'],
                           predecessors=op['predecessors'],**record))
    if sorted(o['component_id'] for o in ir['operations'] if o['component_id'] is not None)!=sorted(quantum):
        raise ValueError('Missing source/component event')
    return dict(events=events,source_macro_map=ir['macro_map'],quantum_metrics=timeline['metrics'],
        full_hybrid_makespan=None,classical_latency=None,ls_makespan_tau=None,qec_rounds=None,nanoseconds=None,
        interpretation='Three terminal X guards deferred by verified full POVM equivalence. Common physical readout plus controller is the full hybrid application; physical component alone is not full source.')
