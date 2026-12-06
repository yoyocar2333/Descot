"""Complete public graph-state admission and native-order structural controls.

Known exact CZ decomposition and stabilizer qualification, not a new scheduler.
No original source instruction, classical bit, or dependency is discarded.
"""
import ast
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import time

import numpy as np
from qiskit import QuantumCircuit, qasm2
from qiskit.quantum_info import Operator
import stim
from tqec.computation.correlation import find_correlation_surfaces

from native_ft_timeline import parity_records
from native_identity_move import boundary_signatures
from native_random_readout import load_complete, source_tableau, qualify_generators
from native_trace import sha
from run_public_audit import inspect_qasm
from public_clifford import component_correlation_surfaces


def generate(directory, parameters):
    """Execute unchanged upstream generator body; omit registration plumbing only."""
    directory=Path(directory);source=(directory/'graphstate.py').read_text()
    tree=ast.parse(source);original=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_circuit')
    body_hash=sha(ast.dump(ast.Module(body=original.body,type_ignores=[])).encode())
    tree.body=[n for n in tree.body if not (isinstance(n,ast.ImportFrom) and n.module=='_registry')]
    original.decorator_list=[];scope={};exec(compile(tree,'pinned_public_graphstate_generator','exec'),scope)
    circuit=scope['create_circuit'](**parameters)
    output=directory/'graphstate_n4_d2_s1.qasm';output.write_text(qasm2.dumps(circuit)+'\n')
    return dict(generator_body_ast_sha256=body_hash,parameters=parameters,original_qasm_sha256=sha(output.read_bytes()),
        original_counts=dict(circuit.count_ops()),edges=[list(circuit.find_bit(q).index for q in item.qubits) for item in circuit.data if item.operation.name=='cz'],
        registration_only_omitted=True)


def expand_source(original_path, expanded_path):
    """CZ(c,t)=H(t),CX(c,t),H(t), retaining every source macro dependency."""
    original_path,expanded_path=Path(original_path),Path(expanded_path)
    original=inspect_qasm(original_path);qc=qasm2.load(original_path)
    if set(original['operation_counts'])-{'h','cz','barrier','measure'}:raise ValueError('Unsupported full graph source retained and rejected')
    n=qc.num_qubits
    if not 2<=n<=6 or qc.num_clbits!=n:raise ValueError('Bounded complete-output profile only')
    expanded=QuantumCircuit(*qc.qregs,*qc.cregs);mapping=[];unitary=QuantumCircuit(n)
    for op,item in zip(original['operations'],qc.data,strict=True):
        qs=[qc.find_bit(q).index for q in item.qubits];cs=[qc.find_bit(c).index for c in item.clbits]
        if op['name']!=item.operation.name or op['qubits']!=qs or op['clbits']!=cs:raise ValueError('Original DAG identities differ')
        start=len(expanded.data)
        if op['name']=='cz':
            expanded.h(qs[1]);expanded.cx(*qs);expanded.h(qs[1]);unitary.cz(*qs)
        else:
            expanded.append(item.operation,qs,cs)
            if op['name']=='h':unitary.h(qs[0])
        mapping.append(dict(original_source_id=op['id'],name=op['name'],qubits=qs,clbits=cs,
            original_predecessors=op['predecessors'],expanded_ids=list(range(start,len(expanded.data)))))
    expanded_path.write_text(qasm2.dumps(expanded)+'\n');program=load_complete(expanded_path)
    if len(program['operations'])!=len(expanded.data):raise ValueError('Lost expanded source event')
    for row in mapping:
        indices=row['expanded_ids'];first=program['operations'][indices[0]]
        macro_edges=[mapping[p]['expanded_ids'][-1] for p in row['original_predecessors']]
        first['predecessors']=sorted(set(first['predecessors'])|set(macro_edges))
        for i in indices:
            op=program['operations'][i];op['original_source_id']=row['original_source_id'];op['source_implementation_part']=i-indices[0]
            if op['name']!=expanded.data[i].operation.name:raise ValueError('Expanded event identity differs')
    tableau=source_tableau(program)
    # Independent original CZ matrices, not another copy of the decomposition.
    if not np.allclose(Operator(unitary).data,tableau.to_unitary_matrix(endian='little'),atol=1e-7,rtol=0):raise ValueError('Full original CZ source unitary differs,including phase')
    program.update(original_source_sha256=original['source_sha256'],original_operations=original['operations'],
        original_operation_counts=original['operation_counts'],source_expansion=mapping,
        decomposition='Exact CZ(c,t)=H(t),CX(c,t),H(t); no adjacent-H cancellation; original source macro predecessors retained in first part.')
    return program


@contextmanager
def native_order_control(router, mode):
    """Observe native enumeration; optionally select one of its own tested orders.

    Same original search executes first. Asc/desc are structural controls, not
    author changes, a new scorer, equal-CPU policies, or extra path searches.
    """
    if mode not in {'author','native_order_ascending','native_order_descending'}:raise ValueError('Unknown native control')
    original_best=router.best_realizable_set_found;original_try=router.try_order
    calls=[];fronts=[];active=None
    def record(order,executable,*args,**kwargs):
        result=original_try(order,executable,*args,**kwargs)
        entry=dict(order=list(order),ready_native_ids=list(executable),selected=json.loads(json.dumps(result)))
        calls.append(entry)
        if active is not None:active.append(entry)
        return result
    def select(*args,**kwargs):
        nonlocal active
        if active is not None:raise ValueError('Unexpected nested native search')
        active=[]
        try:
            step,tried=original_best(*args,**kwargs);candidates=active;began=time.perf_counter()
            front=args[1] if len(args)>1 else kwargs['executable']
            if len(front)>=5:raise ValueError('Bounded control requires actual original enumeration,not SA order reconstruction')
            chosen=None
            if mode!='author':
                order=list(range(len(front)))
                if mode=='native_order_descending':order.reverse()
                chosen=next((c for c in candidates if c['order']==order),None)
                if chosen is None:raise ValueError('Required order absent from original tested enumeration')
                step=chosen['selected']
            if not step:raise ValueError('No native progress; retain failure,never filter candidates')
            fronts.append(dict(ready_native_ids=list(front),actual_native_trials=candidates,
                native_orders_tried=tried,selected=json.loads(json.dumps(step)),mode=mode,
                selection_hook_seconds=time.perf_counter()-began))
            return step,tried
        finally:active=None
    router.try_order=record;router.best_realizable_set_found=select
    try:yield dict(fronts=fronts,all_trial_calls=calls,mode=mode)
    finally:router.try_order=original_try;router.best_realizable_set_found=original_best


def qualify_boundary(circuit,meta,program,targets):
    if meta['external_flows']:return qualify_generators(circuit,meta,program,targets)
    if targets or circuit.num_observables:raise ValueError('Missing required generator correlations')
    n=program['logical_qubits']
    if meta['input_bases']!='z'*n or meta['output_bases']!='z'*n:raise ValueError('Empty basis allowed only for original random-output boundary')
    obs,dets=parity_records(circuit)
    if obs or not circuit.has_all_flows([stim.Flow(measurements=r) for r in dets],unsigned=False):raise ValueError('Signed physical detectors differ')
    signatures=boundary_signatures(circuit,{**meta,'input_block_xy':meta['logical_block_xy'],'output_block_xy':meta['logical_block_xy']})
    for row in dets:
        value=0
        for i in row:value^=signatures[i]
        if value:raise ValueError('Logical input/output probe flips a detector')
    return dict(targets=[],original_readout_bits=n,deterministic_correlation_rank=0,baseline_flow_calls=1,new_shots=0,
        false_accept_bound='Stim signed detector baseline2^-256 per call;exact F2 probes',
        scope='Original uniformly random terminal boundary has no deterministic observable; full original distribution separately qualified and all unitary generators checked in other fixed bases. Not a decoded-error basis.')


def surfaces_for(graph,program,spec):
    """Explicit empty-observable backend API only for proven rank-zero output.

    Pinned BlockGraph's convenience finder raises for empty results, whereas
    its underlying ZX finder returns[] and compile_block_graph accepts[].
    Verify both source uniformity and backend empty rank; do not catch errors.
    """
    n=program['logical_qubits']
    if spec['id']!='original_z' or spec['targets']:
        return component_correlation_surfaces(graph)
    if spec['input_bases']!='z'*n or spec['output_bases']!='z'*n:raise ValueError('Rank-zero source boundary mismatch')
    inverse=source_tableau(program).inverse()
    for mask in range(1,1<<n):
        row=stim.PauliString(n)
        for q in range(n):
            if mask>>q&1:row[q]=3
        pulled=inverse(row)
        if all(p in (0,3) for p in pulled):raise ValueError('Source has deterministic output correlations;empty observable list forbidden')
    surfaces=find_correlation_surfaces(graph.to_zx_graph())
    if surfaces:raise ValueError('Backend/source rank-zero mismatch')
    return []


def original_event_ledger(program,timeline):
    events={e['id']:e for e in timeline['events']};rows=[]
    for source in program['source_expansion']:
        parts=[events[i] for i in source['expanded_ids']]
        rows.append(dict(**source,start_moment=min(p['start_moment'] for p in parts),end_moment=max(p['end_moment'] for p in parts),
            physical_part_events=parts))
    by_id={r['original_source_id']:r for r in rows}
    for r in rows:
        if any(by_id[p]['end_moment']>r['start_moment'] for p in r['original_predecessors']):raise ValueError('Original macro gate/classical dependency violated')
    if Counter(r['name'] for r in rows)!=program['original_operation_counts']:raise ValueError('Lost original source gate')
    return dict(source_events=rows,original_operation_counts=program['original_operation_counts'],
        expanded_operation_counts=program['operation_counts'],terminal_classical_latency_seconds=None,
        scope='Every original source event and macro dependency retained; CZ has all3 actual physical parts,including both H. No T/feedback/magic-state source operations in this workload.')
