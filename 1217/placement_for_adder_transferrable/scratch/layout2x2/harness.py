import sys, importlib.util, traceback
from pathlib import Path
import numpy as np
L = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v", L / "verify" / "v.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
circuit = v.load_local_circuit()
sched = v.orig_sched
w, h, islands, magic_list, cell_roles = sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
init_pos = v.opening_deliberate_yield_mapping(sched, circuit, islands, magic_list, w, h)
# 模擬 notebook 全域環境
for k, val in dict(circuit=circuit, w=w, h=h, magic_list=magic_list, cell_roles=cell_roles,
                   init_pos=init_pos, orig_sched=sched, DIRS=v.DIRS).items():
    setattr(v, k, val)
sys.path.insert(0, str(L.parent / "work"))
import descot_m2_optimal as m2
hg = m2.build_heat_grid_from_baseline(sched, circuit, w, h, init_pos, magic_list, cell_roles)
v.heat_grid = hg
print("heat max", hg.max(), hg.sum())
for name in ("run_variant_schedule",):
    for hw in (0.0, 0.25):
        try:
            r = v.run_variant_schedule(init_pos, prep_ticks=0, factories_per_port=1, heat_weight=hw, audit=False)
            print(name, "hw", hw, "->", r["total_ticks"])
        except Exception:
            traceback.print_exc(limit=3)

