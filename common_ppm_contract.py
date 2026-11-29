"""A common, complete-output Z-PPM contract, using native CircLS hooks.

Commuting measurement permutations and lifetime widening are established
upstream features. This adapter preserves original output reconstruction
and records the full common lifetime instead of conflating compiler IRs.
"""
from contextlib import contextmanager
from copy import deepcopy
import time


def permute_joint_program(program, trace, permutation):
    """Reorder the entire commuting Z-joint stream, including affine signs."""
    n = len(program.ops)
    if sorted(permutation) != list(range(n)) or len(permutation) != n:
        raise ValueError('Require a bijective full permutation')
    if (program.gadgets or len(program.out_bits) != n
            or sorted(trace) != list(range(n))):
        raise ValueError('Require complete gadget-free output reconstruction')
    for i, (op, bit) in enumerate(zip(program.ops, program.out_bits, strict=True)):
        if (op.kind != 'mpp' or len(op.targets) < 2
                or set(op.targets.values()) != {'Z'} or bit.gadgets or bit.rec != i):
            raise ValueError('Declared domain is commuting joint Z measurements')
    out = deepcopy(program)
    out.ops = [deepcopy(program.ops[i]) for i in permutation]
    out.out_bits = [deepcopy(program.out_bits[i]) for i in permutation]
    for j, bit in enumerate(out.out_bits):
        bit.rec = j
    return out, [trace[i] for i in permutation]


def lifetime_ledger(program):
    """All data exist at layer0 through the common terminal PPM boundary.

    Units are PPM-layer ordinals. Physical holding intervals are independently
    recorded from the full compiled circuit in measurement-moment units.
    Neither unit is a QEC-round count or a conversion to Stim TICK.
    """
    n, layers = program.num_data, len(program.ops)
    if n < 1 or layers < 1:
        raise ValueError('Empty program')
    if any(q < 0 or q >= n for op in program.ops for q in op.targets):
        raise ValueError('Target outside declared full data space')
    rows = []
    for q in range(n):
        active = [i for i, op in enumerate(program.ops) if q in op.targets]
        if not active:
            raise ValueError('Unrepresented data patch must not be dropped')
        idle = [i for i in range(layers) if i not in active]
        segments = []
        for i in idle:
            if segments and segments[-1][1] == i:
                segments[-1][1] = i+1
            else:
                segments.append([i, i+1])
        rows.append(dict(patch=f'q{q}',lifetime=[0,layers-1],
            active_ppm_layers=active,protected_idle_ppm_layers=idle,
            protected_idle_segments=segments))
    return dict(unit='PPM-layer index, inclusive lifetime; half-open idle segments',
        patches=rows,total_lifetime_patch_layers=n*layers,
        protected_idle_patch_layers=sum(len(r['protected_idle_ppm_layers']) for r in rows),
        conversion_to_qec_rounds=None,conversion_to_stim_tick=None)


@contextmanager
def native_route_meter(cls):
    """Measure every native _route_result request without changing decisions.

    Outermost wall duration avoids counting nested calls twice. This is the
    native route-result hook boundary, not the complete scheduler/scorer.
    """
    original = cls._route_result
    stats = dict(route_requests=0,outer_route_seconds=0.0,max_nesting=0)
    nesting = 0
    def measured(self, *args, **kwargs):
        nonlocal nesting
        nesting += 1
        stats['route_requests'] += 1
        stats['max_nesting'] = max(stats['max_nesting'],nesting)
        start = time.perf_counter()
        try:
            return original(self,*args,**kwargs)
        finally:
            if nesting == 1:
                stats['outer_route_seconds'] += time.perf_counter()-start
            nesting -= 1
    cls._route_result = measured
    try:
        yield stats
    finally:
        cls._route_result = original
