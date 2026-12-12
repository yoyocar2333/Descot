"""Read-only full hybrid replay; no routing, physical compilation or sampling."""
import gzip,json,sys
from pathlib import Path
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(OUT))
import stim
from run import frozen,SOURCE
from feedback import load,qualify_povm,hybrid_ledger
from native_trace import sha
from native_random_readout import load_complete,qualify_generators,qualify_distribution
from native_port_state import lower_native,graph_native
from native_ft_timeline import compiler_timeline
from native_fault_distance import Fault,forward_signature
from run_native_identity_move import binary


def verify():
    if (OUT/'SNAPSHOT.json').exists():
        for path,h in json.loads((OUT/'SNAPSHOT.json').read_text())['sha256'].items():
            assert sha((ROOT/path).read_bytes())==h,path
    p=frozen(OUT);raw=OUT/'artifacts'
    for path,h in json.loads((OUT/'artifact_hashes.json').read_text()).items():assert sha((OUT/path).read_bytes())==h,path
    ir,component=load(ROOT/SOURCE)
    assert binary(ir)==(OUT/'full_source_ir.json').read_bytes()
    assert component==(OUT/'quantum_component.qasm').read_text()
    assert binary(qualify_povm(ir,component))==(raw/'povm.json').read_bytes()
    program=load_complete(OUT/'quantum_component.qasm');case=json.loads((raw/'input.json').read_text());assert case['program']==program
    native=json.loads((raw/'native.json').read_text())
    base=json.loads((raw/'original.json').read_text());off=json.loads((raw/'patch_off.json').read_text())
    for key in ['steps','schedule_sha256','orders_tried','order_evaluations','gate_route_calls','score_calls','rng_final_sha256']:assert base[key]==off[key],key
    assert native['steps']==off['steps']
    assert json.loads((raw/'default_hs4.json').read_text())['schedule_sha256']==p['default_hs4_hash']
    plan,routes=lower_native(program,p['architecture'],p['mapping'],native['steps'],native['front_states'])
    assert binary(plan)==(raw/'plan.json').read_bytes() and binary(routes)==(raw/'routes.json').read_bytes()
    targets=[]
    for spec in p['qualification_cases']:
        folder=raw/spec['id'];c=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text())
        g,_,_=graph_native(program,plan,routes,spec['input_bases'],spec['output_bases'])
        assert binary(g.to_dict())==(folder/'graph.json').read_bytes()
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        timeline=compiler_timeline(program,plan,g,meta,c,chunks)
        assert binary(timeline)==(folder/'timeline.json').read_bytes()
        assert binary(qualify_generators(c,meta,program,spec['targets']))==(folder/'generators.json').read_bytes()
        targets.extend(t['id'] for t in spec['targets'])
        if spec['id']=='original_z':
            assert binary(qualify_distribution(c,meta,program))==(folder/'joint_distribution.json').read_bytes()
            ledger=hybrid_ledger(ir,timeline)
            assert binary(ledger)==(folder/'hybrid_ledger.json').read_bytes()
            assert len(ledger['events'])==14 and ledger['full_hybrid_makespan'] is None
        d=json.loads((folder/'distance.json').read_text())
        catalog=json.loads(gzip.decompress((folder/'signature_classes.json.gz').read_bytes()))
        assert sum(row['multiplicity'] for row in catalog)==d['fault_channels']
        syndromes={};mask=(1<<c.num_observables)-1
        for row in catalog:
            signature=int(row['signature_hex'],16);syndrome,logical=signature>>c.num_observables,signature&mask
            assert syndrome or not logical
            if syndrome in syndromes:assert syndromes[syndrome]==logical
            syndromes[syndrome]=logical
        for bit,witness in d['witness_by_observable'].items():
            assert len(witness)==3
            faults=[Fault(**{**f,'qubits':tuple(f['qubits'])}) for f in witness]
            signature=forward_signature(c,faults)
            assert not signature>>c.num_observables and signature>>int(bit)&1
        assert d['exact_distance_in_declared_fault_set']==3 and d['witness_by_observable']
        print('PASS',spec['id'],c.num_ticks,'TICK, full5logical basis, stored full fault catalog,0newscan',flush=True)
    assert sorted(targets)==sorted(f'{a}{q}' for a in 'XZ' for q in range(5))
    print('PASS complete14events/3guards/5outputs/32POVMeffects/1024bijectionpairs;0newroutes/compiles/scans/shots',flush=True)


if __name__=='__main__':verify()
