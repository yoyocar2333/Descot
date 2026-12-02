"""Inspect published complete native-XY artifacts without new routing/compile."""
import json
from pathlib import Path
import zipfile

import pytest
import stim

from native_trace import ROOT,sha
from native_port_state import lower_native,graph_native
from native_ft_timeline import compiler_timeline


def test_complete_native_xy_archive_preserves_every_source_and_generator():
    archive=ROOT/'archives/native_port_state_2026-12-02.zip'
    if not archive.exists():pytest.skip('Published raw ZIP required')
    manifest=json.loads((ROOT/'archives/manifest.json').read_text())[archive.name]
    assert sha(archive.read_bytes())==manifest['sha256']
    prefix='results/native_port_state_2026-12-02/artifacts/'
    with zipfile.ZipFile(archive) as z:
        def read(name):return json.loads(z.read(prefix+name))
        case=read('input.json');record=read('native.json')
        plan,routes=lower_native(case['program'],case['architecture'],case['mapping'],record['steps'],record['front_states'])
        assert routes==read('routes.json') and plan==read('plan.json')
        for spec in ['original_z','conjugate_x0','conjugate_x1','conjugate_x2','conjugate_x3']:
            meta=read(spec+'/meta.json');qual=read(spec+'/qualification.json')
            c=stim.Circuit(z.read(prefix+spec+'/ideal.stim').decode())
            graph,_,_=graph_native(case['program'],plan,routes,meta['input_bases'],meta['output_bases'])
            chunks={int(Path(name).stem):[stim.Circuit(z.read(name).decode())] for name in z.namelist() if name.startswith(prefix+spec+'/slices/')}
            actual=compiler_timeline(case['program'],plan,graph,meta,c,chunks)
            assert actual==read(spec+'/timeline.json')
            assert len(actual['events'])==32 and len(actual['logical_h_wall_changes'])==20
            assert qual['all_baseline_flows_passed'] and qual['signed_input_combinations']==16
            assert qual['new_shots']==0 and qual['verified_fault_distance'] is None
            if spec=='original_z':assert len(qual['original_outputs'])==16
            else:assert qual['observable_combination']
    assert len(routes)==4 and all(r['temporal_lift'].startswith('First native turn') for r in routes.values())
