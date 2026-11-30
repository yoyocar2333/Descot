"""Native-wisq observer patch and checked SCMR ledger, without a new scheduler.

The ledger is in original unit slots. It does not implement patch rotations,
FT lowering, factory production, protected physical idle, or a clock conversion.
"""
import ast
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import sys
import types

from core import COMMIT
from validation import validate

ROOT = Path(__file__).resolve().parent
PATCH = ROOT / 'patches/wisq-native-trace-v1.patch'
ROUTER = 'src/wisq/sarouting.py'
ORIGINAL_SHA = '0217c7b3c19b4f7f36e4832bf2291797fe21c7d905d7085d3ad4de9528d1a762'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def observer_only(original, patched):
    """Removing exactly the observer additions must recover the whole module AST."""
    before, after = ast.parse(original), ast.parse(patched)
    fn = next(n for n in after.body if isinstance(n, ast.FunctionDef) and n.name == 'sim_anneal_route')
    if fn.args.args[-1].arg != 'trace' or not isinstance(fn.args.defaults[-1], ast.Constant) or fn.args.defaults[-1].value is not None:
        raise ValueError('Expected trailing optional trace=None')
    fn.args.args.pop(); fn.args.defaults.pop()
    removed = []
    class Strip(ast.NodeTransformer):
        def visit_If(self, node):
            if ast.dump(node.test) == ast.dump(ast.parse('trace is not None', mode='eval').body):
                removed.append(node)
                return None
            return self.generic_visit(node)
    Strip().visit(fn)
    if len(removed) != 2 or ast.dump(before) != ast.dump(after):
        raise ValueError('Non-observer source change')
    return True


def prepare_worktree(upstream, target):
    upstream, target = Path(upstream).resolve(), Path(target).resolve()
    pin = subprocess.check_output(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], text=True).strip()
    original = (upstream / ROUTER).read_bytes()
    if pin != COMMIT or sha(original) != ORIGINAL_SHA:
        raise ValueError('Pinned original router differs')
    if subprocess.check_output(['git', '-C', str(upstream), 'status', '--porcelain'], text=True):
        raise ValueError('Preserve dirty upstream checkout')
    if target.exists():
        raise FileExistsError('Use a fresh isolated worktree')
    subprocess.run(['git', '-C', str(upstream), 'worktree', 'add', '--detach', str(target), COMMIT], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(target), 'apply', '--check', str(PATCH)], check=True)
    subprocess.run(['git', '-C', str(target), 'apply', str(PATCH)], check=True)
    changed = subprocess.check_output(['git', '-C', str(target), 'diff', '--name-only'], text=True).splitlines()
    if changed != [ROUTER]:
        raise ValueError('Unexpected worktree changes')
    observer_only(original, (target / ROUTER).read_bytes())
    return target


def load_router(repo, name):
    """Separate namespaces keep the untouched and patched modules independent."""
    repo = Path(repo).resolve()
    if name in sys.modules:
        raise ValueError('Use a fresh module namespace')
    package = types.ModuleType(name)
    package.__path__ = [str(repo / 'src/wisq')]
    sys.modules[name] = package
    return importlib.import_module(name + '.sarouting')


def bend_count(path, width):
    directions = [(b % width - a % width, b // width - a // width) for a, b in zip(path, path[1:])]
    if any(abs(x) + abs(y) != 1 for x, y in directions):
        raise ValueError('Nonlocal path edge')
    return sum(a != b for a, b in zip(directions, directions[1:]))


def ledger(router, program, architecture, mapping, steps, observed):
    """Check each observed transition and retain native occupancy/lifetimes."""
    gates = program['routing_gates']; mapping = dict(mapping)
    checked = validate(gates, architecture, mapping, steps)
    if not checked['valid']:
        raise ValueError('Illegal native route')
    if len(observed) != len(steps):
        raise ValueError('Missing native slot observation')
    remaining = dict(enumerate(gates)); criticality = router.build_crit_dict_fast(gates)
    width = architecture['width']; data = sorted(mapping.values()); rows = []
    busy = {q: [] for q in mapping}
    for slot, (step, event) in enumerate(zip(steps, observed)):
        ready, rest = router.executable_subset(remaining)
        selected = [gid for gid, _, _ in step]
        after = {**{gid: remaining[gid] for gid in ready if gid not in selected}, **rest}
        if event['slot_index'] != slot or list(event['remaining_before']) != list(remaining) or list(event['ready_ids']) != list(ready):
            raise ValueError('Incorrect observed input state')
        if json.dumps(event['selected']) != json.dumps(step) or list(event['remaining_after']) != list(after):
            raise ValueError('Incorrect observed transition')
        routes = []
        for gid, qubits, path in step:
            for q in qubits:
                busy[q].append(slot)
            route = dict(routed_id=gid, source_id=program['routed_source_ids'][gid],
                         operation=program['routing_operations'][gid], qubits=qubits,
                         ancilla_path=list(path), criticality=criticality[gid],
                         ancilla_internal_bends=bend_count(path, width),
                         data_entry_vector=[path[0] % width - mapping[qubits[0]] % width,
                                            path[0] // width - mapping[qubits[0]] // width])
            if len(qubits) == 2:
                route['full_contact_bends'] = bend_count([mapping[qubits[0]], *path, mapping[qubits[1]]], width)
                route['target_exit_vector'] = [path[-1] % width - mapping[qubits[1]] % width,
                                               path[-1] // width - mapping[qubits[1]] // width]
                route['magic_source_candidates'] = []
            else:
                route['full_contact_bends'] = None
                route['target_exit_vector'] = None
                route['magic_source_candidates'] = sorted(f for f in architecture['magic_states']
                    if f // width == path[-1] // width and abs(f % width - path[-1] % width) == 1)
            routes.append(route)
        ancilla = sorted(v for _, _, path in step for v in path)
        rows.append(dict(slot_index=slot, start_scmr_slot=slot, end_scmr_slot=slot+1,
                         remaining_before=list(remaining), ready_ids=list(ready), remaining_after=list(after),
                         routes=routes, orders_tried=event['orders_tried'],
                         chosen_criticality=sum(criticality[i] for i in selected),
                         data_faces_live=data, magic_facilities_reserved=architecture['magic_states'],
                         ancilla_faces_occupied=ancilla))
        remaining = after
    if remaining:
        raise ValueError('Incomplete native route')
    depth = len(steps)
    lifetimes = [dict(qubit=q, face=mapping[q], start_scmr_slot=0, end_scmr_slot=depth,
                      routed_busy_slots=busy[q], unrouted_slots=[i for i in range(depth) if i not in busy[q]]) for q in sorted(mapping)]
    return dict(profile='original_scmr_unit_slot_v1', slots=rows, data_lifetimes=lifetimes,
                resource_scope='All mapped routed data live for full schedule; paths live one slot; factory faces statically reserved. Not a full physical footprint or factory-production model.',
                orientation_scope='Native fixed control vertical-neighbor / target horizontal-neighbor ports; no dynamic X/Z orientation or movement state added.',
                scmr_routing_time_steps=depth, data_face_slots=len(data)*depth,
                ancilla_face_slots=sum(len(r['ancilla_faces_occupied']) for r in rows),
                ls_makespan_tau=None, h_layers=None, template_blocks_z=None, qec_rounds=None,
                stim_ticks=None, rotation_events=None, movement_events=None, physical_protected_idle=None)
