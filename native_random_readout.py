"""Complete terminal-output validation for bounded Clifford native programs.

Known stabilizer flows/GF(2), not a decoder, noise model, scorer or novelty.
Intrinsic randomness is preserved: deterministic constraints are NOT n outputs.
"""
from fractions import Fraction
from itertools import product
import stim

from native_ft_timeline import parity_records
from native_identity_move import boundary_signatures
from public_clifford import patch_data,logical_circuit
from run_original_objective import complete_source


def load_complete(path):
    p=complete_source(path);n=p['logical_qubits']
    if not 2<=n<=6 or p['classical_bits']!=n:raise ValueError('Bounded complete n-output profile requires2..6 qubits')
    if set(p['operation_counts'])-{'h','x','cx','measure','barrier'}:raise ValueError('Unsupported complete source retained and rejected')
    reads=[o for o in p['operations'] if o['name']=='measure']
    if sorted(o['qubits'][0] for o in reads)!=list(range(n)) or sorted(o['clbits'][0] for o in reads)!=list(range(n)):
        raise ValueError('Require complete bijective original terminal readout')
    p['terminal_readout']=[dict(qubit=o['qubits'][0],classical_bit=o['clbits'][0]) for o in reads]
    return p


def source_tableau(program,include_x=True):
    # Analysis-only identity extension retains declared but untouched qubits.
    c=logical_circuit(program,include_x);c.append('I',[program['logical_qubits']-1])
    return stim.Tableau.from_circuit(c)


def qualification_cases(program):
    """Every X/Z input generator; deduplicate boundary pairs, never targets."""
    n=program['logical_qubits'];tableau=source_tableau(program,False);groups={}
    for axis in 'ZX':
        for q in range(n):
            out=tableau.z_output(q) if axis=='Z' else tableau.x_output(q)
            axes=str(out)[1:].replace('_','I')
            if 'Y' in axes:raise ValueError('Required Y output boundary is unsupported; retain source and reject')
            ib='z'*n if axis=='Z' else 'z'*q+'x'+'z'*(n-q-1)
            ob=axes.replace('I','Z').lower()
            key=(ib,ob)
            groups.setdefault(key,[]).append(dict(id=f'{axis}{q}',flow='I'*q+axis+'I'*(n-q-1)+axes))
    groups.setdefault(('z'*n,'z'*n),[])
    result=[]
    for i,((ib,ob),targets) in enumerate(groups.items()):
        result.append(dict(id='original_z' if ib==ob=='z'*n else f'basis_{i:02}',input_bases=ib,output_bases=ob,targets=targets))
    return result


def qualify_generators(circuit,meta,program,targets):
    n=program['logical_qubits'];flows=meta['external_flows'];obs,dets=parity_records(circuit)
    if len(flows)!=len(obs) or not flows:raise ValueError('Missing declared deterministic correlation basis')
    unitary=source_tableau(program,False);full=source_tableau(program)
    relations=[]
    for f in flows:
        a=stim.PauliString(f[:n]);b=stim.PauliString(f[n:])
        if unitary(a)!=b:raise ValueError('Full source H/CX generator differs')
        frame=sum(meta['frame_x'][q] if p=='Z' else meta['frame_z'][q] if p=='X' else 0 for q,p in enumerate(f[n:]))%2
        expected=b.copy();expected.sign=(-1)**frame
        if full(a)!=expected:raise ValueError('Original frame or source phase differs')
        relations.append(dict(input=str(a),physical_output=str(b),source_output=str(expected)))
    if not circuit.has_all_flows([stim.Flow(measurements=r) for r in obs+dets],unsigned=False):raise ValueError('Signed physical baseline flow mismatch')
    adapted={**meta,'input_block_xy':meta['logical_block_xy'],'output_block_xy':meta['logical_block_xy']}
    signatures=boundary_signatures(circuit,adapted)
    def xor(row):
        out=0
        for i in row:out^=signatures[i]
        return out
    if any(xor(r) for r in dets):raise ValueError('Logical probe caused detector flip')
    expected=[sum(1<<q for q,p in enumerate(f[:n]) if p!='I')|sum(1<<(n+q) for q,p in enumerate(f[n:]) if p!='I') for f in flows]
    if [xor(r) for r in obs]!=expected:raise ValueError('Physical input/final position probe differs')
    checked=[]
    for target in targets:
        found=None
        for mask in range(1,1<<len(flows)):
            p=stim.PauliString(2*n)
            for i,row in enumerate(flows):
                if mask>>i&1:p*=stim.PauliString(row)
            if str(p)[1:].replace('_','I')==target['flow']:found=[i for i in range(len(flows)) if mask>>i&1];break
        if found is None:raise ValueError('Required full-unitary generator missing: '+target['id'])
        checked.append(dict(**target,observable_combination=found))
    return dict(targets=checked,relations=relations,deterministic_correlation_rank=len(obs),
        original_readout_bits=n,baseline_flow_calls=1,false_accept_bound='Stim signed baseline2^-256 per call; exact F2 input/output probes',
        input_sign_combinations=1<<n,final_logical_probes=n,new_shots=0,
        scope='Full source generator/phase/position qualification. Correlation rank is not number of original output bits.')


def _pauli_bits(p):
    x,z=p.to_numpy(bit_packed=True)
    return int.from_bytes(x.tobytes(),'little'),int.from_bytes(z.tobytes(),'little')


def measurement_constraints(circuit):
    """All affine measurement relations, from complete Stim stabilizer flows.

    Choi stabilizers use the TRANSPOSE of the input Pauli. Quantum columns
    are eliminated with phase; surviving Z-inputs have known+1 under|0>.
    No measurement records or physical gates are removed from the model.
    """
    n=circuit.num_qubits;clean=stim.Circuit()
    for inst in circuit.flattened():
        if inst.name in ('DETECTOR','OBSERVABLE_INCLUDE'):continue
        if inst.name not in {'QUBIT_COORDS','SHIFT_COORDS','TICK','R','RX','H','S','S_DAG','X','Y','Z','CX','CZ','M','MX'}:raise ValueError('No noisy/unsupported physical flow qualification')
        if inst.name not in {'QUBIT_COORDS','SHIFT_COORDS'} and (inst.gate_args_copy() or any(not t.is_qubit_target for t in inst.targets_copy())):raise ValueError('No noise/classical feedback in physical flow qualification')
        clean.append(inst)
    pivots={};constraints={};flow_count=0
    for f in clean.flow_generators():
        a,b=f.input_copy(),f.output_copy();ax,az=_pauli_bits(a);bx,bz=_pauli_bits(b)
        m=0
        for i in f.measurements_copy():
            if not 0<=i<circuit.num_measurements:raise ValueError('Unexpected relative flow measurement')
            m^=1<<i
        if f.included_observables_copy():raise ValueError('Unexpected observable annotation in physical flow')
        x=ax|(bx<<n);z=az|(bz<<n)|(m<<(2*n))
        sign=int(a.sign.real<0)^int(b.sign.real<0)
        phase=(-(ax&az).bit_count()+(bx&bz).bit_count()+2*sign)%4
        key=ax|(bx<<n)|(bz<<(2*n));flow_count+=1
        while key:
            pivot=key.bit_length()-1
            if pivot not in pivots:pivots[pivot]=(key,x,z,phase);break
            k,px,pz,pp=pivots[pivot]
            phase=(phase+pp+2*(z&px).bit_count())%4;x^=px;z^=pz;key^=k
        if key:continue
        if phase%2:raise ValueError('Nonreal measurement constraint phase')
        row=z>>(2*n);bit=phase//2
        while row:
            pivot=row.bit_length()-1
            if pivot not in constraints:constraints[pivot]=(row,bit);break
            pr,pb=constraints[pivot];row^=pr;bit^=pb
        if not row and bit:raise ValueError('Inconsistent deterministic measurements')
    return constraints,dict(stim_flow_generators=flow_count,quantum_elimination_rank=len(pivots),measurement_relation_rank=len(constraints),
        method='Known signed stabilizer-flow elimination including input transpose; no DEM/sampler/noise')


def expectation(row,constraints):
    sign=0
    while row:
        pivot=row.bit_length()-1
        if pivot not in constraints:return 0
        r,b=constraints[pivot];row^=r;sign^=b
    return (-1)**sign


def right_inverse(rows,n):
    a=rows.copy();u=[1<<i for i in range(len(rows))];pivots=[];rank=0
    for col in range(n):
        pivot=next((i for i in range(rank,len(a)) if a[i]>>col&1),None)
        if pivot is None:continue
        a[rank],a[pivot]=a[pivot],a[rank];u[rank],u[pivot]=u[pivot],u[rank]
        for i in range(len(a)):
            if i!=rank and a[i]>>col&1:a[i]^=a[rank];u[i]^=u[rank]
        pivots.append(col);rank+=1
    if rank!=len(rows):raise ValueError('Dependent deterministic output correlations')
    result=[0]*n
    for col,r in zip(pivots,u):result[col]=r
    for i,r in enumerate(rows):
        value=0
        for q,c in enumerate(result):
            if r>>q&1:value^=c
        if value!=1<<i:raise AssertionError('Invalid GF2 right inverse')
    return result


def _xor_selected(values,mask):
    out=0
    for i,v in enumerate(values):
        if mask>>i&1:out^=v
    return out


def original_output_rows(circuit,meta,program):
    """All n corrected ORIGINAL logical readout rows, including random bits.

    Choose a fixed GF2 gauge from compiler correlations and final data parity;
    independently validate its entire joint distribution below. It is not a
    decoder or a complete decoded-any-error observable definition.
    """
    n=program['logical_qubits']
    if sorted(r['qubit'] for r in program['terminal_readout'])!=list(range(n)) or sorted(r['classical_bit'] for r in program['terminal_readout'])!=list(range(n)):raise ValueError('Incomplete source classical mapping')
    if meta['input_bases']!='z'*n or meta['output_bases']!='z'*n:raise ValueError('Original Z boundaries required')
    data=[set(patch_data(circuit,meta,q)) for q in range(n)];rows=[0]*n;seen=[set() for _ in range(n)]
    epoch=0;count=0
    for inst in circuit.flattened():
        if inst.name=='TICK':epoch+=1
        if inst.name in ('M','MX'):
            for t in inst.targets_copy():
                if inst.name=='M' and epoch==circuit.num_ticks:
                    for q,sites in enumerate(data):
                        if t.value in sites:rows[q]^=1<<count;seen[q].add(t.value)
                count+=1
    if seen!=data:raise ValueError('Missing original final-data readout')
    obs,_=parity_records(circuit);obs_rows=[sum(1<<i for i in r) for r in obs]
    flows=meta['external_flows']
    if any(set(f[n:])-{'I','Z'} for f in flows):raise ValueError('Non-Z correlation in original readout')
    frows=[sum(1<<q for q,p in enumerate(f[n:]) if p=='Z') for f in flows]
    inverse=right_inverse(frows,n)
    correction=[o^_xor_selected(rows,f) for o,f in zip(obs_rows,frows)]
    corrected=[b^_xor_selected(correction,c) for b,c in zip(rows,inverse)]
    sig=boundary_signatures(circuit,{**meta,'input_block_xy':meta['logical_block_xy'],'output_block_xy':meta['logical_block_xy']})
    input_responses=[]
    for q,row in enumerate(corrected):
        value=0
        for i in range(count):
            if row>>i&1:value^=sig[i]
        if value>>n!=1<<q:raise ValueError('Original output lost an independent final logical probe')
        input_responses.append(value&((1<<n)-1))
    classical=[None]*n;offsets=[None]*n;response=[None]*n
    for read in program['terminal_readout']:
        q,c=read['qubit'],read['classical_bit'];classical[c]=corrected[q];offsets[c]=meta['frame_x'][q];response[c]=input_responses[q]
    if any(v is None for v in classical+offsets+response):raise ValueError('Incomplete source classical mapping')
    return classical,offsets,response,dict(correlation_rank=len(frows),original_output_bits=n,
        classical_record_rows=[[i for i in range(count) if row>>i&1] for row in classical],frame_offsets=offsets,
        gauge_right_inverse=inverse,final_logical_probe_matrix='identity on all original qubits',
        scope='All original bits. Right-inverse gauge fixed by compiler correlations,not fitted to source probabilities. Random outcomes retained.')


def qualify_distribution(circuit,meta,program):
    rows,offsets,response,readout=original_output_rows(circuit,meta,program)
    constraints,certificate=measurement_constraints(circuit);n=len(rows)
    inv=source_tableau(program).inverse();characters=[]
    for mask in range(1<<n):
        row=_xor_selected(rows,mask);value=expectation(row,constraints)
        if sum(offsets[q] for q in range(n) if mask>>q&1)%2:value=-value
        observable=stim.PauliString(n)
        for read in program['terminal_readout']:
            if mask>>read['classical_bit']&1:observable[read['qubit']]=3
        pullback=inv(observable);px,pz=_pauli_bits(pullback)
        for signed in range(1<<n):
            actual=value*((-1)**((signed&_xor_selected(response,mask)).bit_count()%2))
            expected=0 if px else (-1)**(int(pullback.sign.real<0)+(pz&signed).bit_count())
            if actual!=expected:raise ValueError('Complete original-output joint distribution differs')
        characters.append(value)
    masses=[]
    for output in range(1<<n):
        mass=Fraction(sum(value*((-1)**((mask&output).bit_count()%2)) for mask,value in enumerate(characters)),1<<n)
        if mass<0:raise ValueError('Negative reconstructed stabilizer probability')
        if mass:masses.append(dict(classical_bits=[output>>q&1 for q in range(n)],probability=str(mass)))
    if sum(Fraction(x['probability']) for x in masses)!=1:raise ValueError('Incomplete original distribution')
    return dict(readout=readout,physical_measurement_flow_certificate=certificate,
        all_original_output_characters=characters,zero_input_joint_distribution=masses,
        checked_signed_input_combinations=1<<n,characters_per_input=1<<n,total_exact_character_checks=1<<(2*n),
        independent_original_output_bits=n,intrinsic_random_bits=n-(sum(v!=0 for v in characters).bit_length()-1),
        new_shots=0,scope='Exact complete terminal joint distribution and all signed Z inputs,known Clifford affine/Walsh algebra. No decoded-any-error metric,noise/DEM or sampling.')
