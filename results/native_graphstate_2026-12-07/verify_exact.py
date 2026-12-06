"""Independent exact signed-flow replay, without thousands of repeated flow tests.

Uses the already frozen complete stabilizer-flow/GF2 relation implementation.
This validates the same predicates independently of the research Stim baseline
checker; it is not a new decoder, noise model, scorer or research compilation.
"""
import argparse,gzip,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import stim
from native_trace import sha
from native_random_readout import measurement_constraints,expectation,qualify_distribution
from native_graphstate import qualify_boundary,original_event_ledger
from native_port_state import lower_native,graph_native
from native_fault_distance import certify
from native_ft_timeline import compiler_timeline
from run_native_graphstate import frozen,program,proof_key
from run_native_identity_move import binary
OUT=Path(__file__).resolve().parent;RAW=OUT/'artifacts'


class ExactFlowCircuit:
    def __init__(self,circuit):
        self.circuit=circuit;self.constraints,self.certificate=measurement_constraints(circuit);self.checked=0
    def __getattr__(self,name):return getattr(self.circuit,name)
    def has_all_flows(self,flows,*,unsigned=False):
        if unsigned:raise ValueError('Signed exact checks only')
        for flow in flows:
            a,b=flow.input_copy(),flow.output_copy()
            if len(a) or len(b) or a.sign!=1 or b.sign!=1 or flow.included_observables_copy():raise ValueError('Measurement-only signed baseline predicate required')
            row=0
            for m in flow.measurements_copy():
                if not 0<=m<self.circuit.num_measurements:raise ValueError('Invalid record dependency')
                row^=1<<m
            self.checked+=1
            if expectation(row,self.constraints)!=1:return False
        return True


def phase(folder,p,targets):
    circuit=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text())
    exact=ExactFlowCircuit(circuit);result=qualify_boundary(exact,meta,p,targets);old=json.loads((folder/'qualification.json').read_text())
    # Legacy randomized-check provenance is not attributed to this exact replay.
    ignored={'false_accept_bound','baseline_flow_calls'}
    assert {k:v for k,v in result.items() if k not in ignored}=={k:v for k,v in old.items() if k not in ignored}
    return dict(exact_signed_baseline_relations=exact.checked,measurement_flow_certificate=exact.certificate,
        phase_source_position_fields_equal=True,stim_randomized_baseline_calls=0)


def replay(one=None):
    begin=time.perf_counter();protocol=frozen(OUT);p=program();details=[]
    specs=json.loads((RAW/'candidate_freeze.json').read_text())['cases']
    if one:
        mode,case=one.split('/');spec=next(s for s in specs if s['mode']==mode and s['id']==case)
        result=phase(RAW/one,p,spec['targets']);result.update(elapsed_seconds=time.perf_counter()-begin,
            scope='One independent exact-measurement-flow predicate preflight on existing research circuit;0newroute/compile/structuralscan/distribution/samples.')
        return result
    for f,h in json.loads((OUT/'artifact_hashes.json').read_text()).items():assert sha((RAW/f).read_bytes())==h,f
    assert binary(p)==(RAW/'program.json').read_bytes();seen=set();scans=distributions=0
    for spec in specs:
        base=RAW/spec['mode'];folder=base/spec['id'];native=json.loads((base/'native.json').read_text())
        plan,routes=lower_native(p,protocol['architecture'],protocol['mapping'],native['steps'],native['front_states'])
        assert binary(plan)==(base/'plan.json').read_bytes() and binary(routes)==(base/'routes.json').read_bytes()
        g,_,_=graph_native(p,plan,routes,spec['input_bases'],spec['output_bases']);assert sha(binary(g.to_dict()))==spec['graph_sha256']
        c=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text());assert proof_key(spec['graph_sha256'],meta,p,spec)==spec['proof_key']
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        timeline=compiler_timeline(p,plan,g,meta,c,chunks)
        assert binary(timeline)==(folder/'timeline.json').read_bytes()
        assert binary(original_event_ledger(p,timeline))==(folder/'original_events.json').read_bytes()
        start=time.perf_counter();row=dict(mode=spec['mode'],case=spec['id'],proof_key=spec['proof_key'])
        if spec['proof_key'] not in seen:
            row.update(phase(folder,p,spec['targets']))
            if c.num_observables:
                ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1});d,cat=certify(c,crosscheck_ticks=ticks)
                assert binary(d)==(folder/'distance.json').read_bytes() and binary(cat)==gzip.decompress((folder/'signature_classes.json.gz').read_bytes());scans+=1
            if spec['id']=='original_z':assert binary(qualify_distribution(c,meta,p))==(folder/'original_readout.json').read_bytes();distributions+=1
            seen.add(spec['proof_key'])
        else:
            reuse=json.loads((folder/'exact_reuse.json').read_text());assert reuse['proof_key']==spec['proof_key']
            for f in ['ideal.stim','qualification.json','distance.json','signature_classes.json.gz','original_readout.json']:
                if (folder/f).exists():assert (folder/f).read_bytes()==(RAW/reuse['origin']/f).read_bytes()
            row['exact_alias_verified']=True
        row['predicate_seconds']=time.perf_counter()-start;details.append(row)
        print('PASS',spec['mode'],spec['id'],'source/phase/timeline/original-readout/declared-proof;0newroute/compile/shots',flush=True)
    return dict(status='pass',candidate_basis_records=len(specs),unique_exact_phase_proofs=len(seen),structural_scans=scans,
        full_original_distribution_checks=distributions,details=details,elapsed_seconds=time.perf_counter()-begin,
        new_routes=0,new_compiles=0,new_shots=0,stim_randomized_baseline_calls=0,
        scope='Complete independent exact signed stabilizer-flow elimination plus known F2 position/source probes;legacy randomized bound not claimed as an executed call here. Rank0 original readouts fully checked;distance remains scoped to nonempty deterministic bases.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--one');args=parser.parse_args()
    result=replay(args.one);path=OUT/('exact_preflight.json' if args.one else 'verification_exact.json')
    path.write_bytes(binary(result));print(path,flush=True)
