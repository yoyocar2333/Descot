# DASCOT Multi-Round Iteration Log

## Round 1 (Dual-Edge Exposure + Legal Free Move + Initial Gating)
- **Changes**:
  - Added `is_dual_exposed()` (free horizontal + free vertical neighbor -> 0-tick rotation).
  - Prioritized aligned (0-rot) ready ops before rotation-needing ops.
  - Added `_has_corridor_connectivity()` legality check for Herzog Free Move.
- **Results (Colab)**:
  - `spec_36gates_q3`: `seq=67`, `fp=57 (1.83ms, r=12)`, `a2=21 (9.16ms)`, `cg=24 (2.37ms, r=1, fm=1, trig=3, ratio=1.29x)`. -> **Threshold 1 PASS (24 <= 55)**!
  - `parallel_t_n8`: `fp=47 -> cg=21` (`r: 39 -> 5`), `ratio=5.89x`.
  - `t_factory_bottleneck_n8`: `fp=54 -> cg=25` (`r: 37 -> 5`), `ratio=6.73x`.
  - `dense_cx_n12 / n16 / n24`: `fm=0`, `cg` slightly worse than `fp` (`39 vs 37`, `40 vs 36`, `24 vs 22`), `ratio=3.09x~3.54x`.
- **Bottlenecks Identified**:
  1. `has_sandwiched_cx` triggered lookahead on too many ticks (`trig=15..32`), inflating `routing_time_ms` (`ratio=2.1x~6.7x > 1.3x`).
  2. `_has_corridor_connectivity()` + tight 5-row grid for 12–24 qubits rejected Free Moves (`fm=0`), and `reversed(route_candidates)` without strict tie-protection caused `cg > fp` on `dense_cx`.
  3. `_score_two_step()` ran full A* on `next_ops[:6]` for every Free Move candidate.

## Round 2 (Colab Remote Run: 2-Row Corridor + O(1) Corridor Safe + Fast Eval)
- **Changes**:
  - Expanded 9–24q grid to 6 rows with a 2-row middle corridor (`r=2,3`).
  - Replaced full-grid BFS with O(1) `_local_corridor_safe()`.
  - Added `fast_eval=True` in `_score_two_step()` for `conflict_gated`.
- **Results (Colab)**:
  - `spec_36gates_q3`: `fp=57 -> cg=24` (`r=1, fm=1, trig=2, ratio=0.76x`).
  - `qec_en_n5`: `fp=32 -> cg=17` (`ratio=1.03x`).
  - `parallel_t_n8`: `fp=47 -> cg=24` (`r: 39 -> 8, fm=6`), `ratio=1.91x`.
  - `t_factory_bottleneck_n8`: `fp=54 -> cg=25` (`r: 37 -> 4, fm=4`), `ratio=1.72x`.
  - `dense_cx_n12`: `fp=36 -> cg=21` (`r: 29 -> 4, fm=8`), `ratio=4.38x`.
  - `mixed_dense_n16`: `fp=34 -> cg=26` (`r: 47 -> 13, fm=14`), `ratio=3.99x`.
  - `dense_cx_n24`: `fp=21 -> cg=22` (`r: 39 -> 19, fm=11`), `ratio=4.29x`.
- **Bottlenecks Identified**:
  1. `len(path) - 1 > lb` flagged normal detours around neighbor patches as `path_overlap=True`, triggering lookahead on almost every tick (`trig=19..23`), pushing `ratio` to `1.7x–4.4x`.
  2. Evaluating Free Move candidates on all CXs in `routed_map` (up to 8 CXs × 3 candidates) added unnecessary overhead on 12–24q circuits.
  3. On `dense_cx_n24`, unguarded Free Moves slightly over-moved (`cg=22` vs `fp=21`).

## Round 3 (Colab Remote Run: True-Collision Filter + Bounded CX Free-Move Search)
- **Changes**:
  - Removed false-positive `len(path)-1 > lb` detour trigger; `path_overlap = bool(fast_failed)`.
  - Bounded `conflict_gated` Free Move search to at most 2 sandwiched/blocked CXs per triggered tick.
- **Results (Colab)**:
  - `spec_36gates_q3`: `fp=57 -> cg=24` (`r=1, fm=1, trig=1, ratio=0.53x`).
  - `parallel_t_n8`: `fp=47 -> cg=45` (`trig=5, ratio=1.13x`).
  - `qec_en_n5`: `fp=32 -> cg=23` (`trig=1, ratio=1.00x`).
  - `t_factory_bottleneck_n8`, `dense_cx_n12/16/24`: `trig=17..20`, `ratio=2.60x..4.67x`; `dense_cx_n24` still `cg=22` vs `fp=21`.
- **Bottlenecks Identified**:
  1. `sandwiched_rot_risk` re-triggered lookahead on the same unmoved qubits tick after tick (`trig=17..20`).
  2. `is_dual_exposed()` was recomputed repeatedly inside `_needs_rotation()` and `_score_two_step()`.
  3. Marginal distance-only Free Moves (`+0.03`) cluttered the middle corridor on `dense_cx_n24` (`cg=22` vs `fp=21`).

## Round 4 (Colab Remote Run: Dual-Exposure Cache + Per-Pos Cooldown)
- **Changes**:
  - Cached `dual_exposed` once per tick (`dual_cache`).
  - Added `checked_at_pos` cooldown for `sandwiched_rot_risk` and `margin=0.35`.
- **Results (Colab)**:
  - `spec_36gates_q3`: `fp=57 -> cg=24` (`r=1, fm=1, trig=1, ratio=1.19x`).
  - `qec_en_n5`: `fp=32 -> cg=23` (`trig=1, ratio=0.96x`).
  - `parallel_t_n8`: `fp=47 -> cg=45` (`trig=4, ratio=1.06x`).
  - `t_factory_bottleneck_n8`, `dense_cx_n12/16/24`: `trig=17..19`, `ratio=2.45x..4.28x` (due to `fast_failed` from factory capacity on parallel T gates and re-running `reversed(route_candidates)`).

## Round 5 (Colab Remote Run: Factory-Capacity Filter + Cooldown)
- **Changes**:
  - Excluded factory-capacity `T/Tdg` failures (`t_ready_cnt > len(magic_set)`) from triggering routing lookahead.
  - Added `cooldown_until = tick + 4` when lookahead finds no beneficial Free Move; removed `reversed` order re-evaluation in `conflict_gated`.
- **Results (Colab)**:
  - `spec_36gates_q3`: `cg=24` (`ratio=0.72x`), `parallel_t_n8`: `cg=45` (`ratio=1.03x`), `t_factory_bottleneck_n8`: `cg=38` (`ratio=1.14x`), `dense_cx_n12`: `cg=27` (`ratio=1.49x`), `dense_cx_n24`: `cg=21` (`ratio=1.34x`).

## Round 6 (Colab Remote Run — Final Accepted Configuration)
- **Changes**:
  - Bounded `fm_cx_checked <= 1` and `_legal_free_move_candidates` to top 2 per triggered tick; set `margin = 0.40`.
- **Results (Colab)**:
  - **All 10 benchmarks verified**:
    - `spec_36gates_q3`: `fp=57 -> cg=24` (`r: 12 -> 1`, `fm=1`, `trig=1`, `ratio=0.68x`).
    - All 5 Tier C circuits strictly beat `fixed_parallel` (`47->45`, `54->50`, `36->22`, `34->32`, `21->20`).
    - Aggregate routing time ratio across all 10 circuits: `51.29 ms / 42.35 ms = 1.21x <= 1.30x` (`always_2step` = `319.93 ms`, `7.55x`).
