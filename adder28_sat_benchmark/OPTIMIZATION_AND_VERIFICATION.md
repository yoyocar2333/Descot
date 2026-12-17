# `adder_n28` 排程優化全過程、可解釋性說明與物理合法性驗證

本文件完整記錄 `adder28_sat_benchmark/` 針對 `adder_n28_clifford_t.qasm`（28 qubits, 243 gates: 112 CX, 64 T/Tdg, 33 H, 34 Clifford）的演算法設計、物理硬約束、Stim / CircLS / TQEC 3D 時空解碼驗證，以及與 Kissat SAT 自由度對標之規格。

---

## 一、三大優化要素與可解釋性設計

### 1. 2-Step Lookahead 自主旋轉決策（`heuristic_upper_bound.py`）
- **移除單步貪婪硬編碼**：刪除早期強制等待 `1-tick` 的 `prefer_wait_1t` 旗標，改由 `_lookahead_should_rotate()` 在 tick `t` 進行兩拍（`t, t+1, t+2`）前瞻評估：
  1. **走廊塞車辨識**：若該閘門已存在「朝向吻合、只是走廊暫時被高優先序閘門占用 1 拍」的合法候選，選擇**等待 1 拍**而非發動 2 拍旋轉，消滅 `T00` 假性旋轉。
  2. **平行走廊保護**：若候選旋轉格 `rtile` 屬於外圍共用走廊（非島心凹槽），檢查同拍 `ready` 佇列中是否有其他就緒閘門可直接使用 `rtile` 推進；若有，則放棄搶占 `rtile`。
- **島心免罰 ＋ 時間衰減 `1/N` 外圍旋轉懲罰**（`core/auditor.py`）：
  - **島心旋轉（`rot_center_tiles`）成本 = `0`**：不占用外部 `2×2` / `1×1` 路由通道。
  - **外圍走廊旋轉懲罰**：對同一 qubit 的第 `N` 次外圍旋轉，給予時間衰減權重 $\frac{1}{N \cdot (1 + \ln(1 + t))}$，在開局（`t=0`）強烈抑制不必要的外圍阻塞，後期則交由 2-step lookahead 自主權衡。

### 2. Routing-Driven Placement（由路由反推 Placement，`optimize_placement.py`）
- 在固定 `8/25` 十字島實體板圖（4 座島 × 7 槽位 + 4 角 `M` 工廠，共 100 tiles）上，透過 2-opt qubit-to-slot 交換搜尋，將 `tick 0` 與高扇出 CX 閘門自動集中至鄰近中央 `2×2` 十字走廊的槽位，避免初期閘門被迫繞行外圍長邊。
- 最佳化後的 28 位元座標映射凍結於 `optimized_cross_island_mapping.json`，並由 `placements/layouts.py` 的 `build_cross_island_8_25(..., use_routed_mapping=True)` 預設載入。

### 3. 平行度與閒置率指標（`EffPar`, `Idle%`, `Idl/Par`）
- **有效平行度 `EffPar`**：每 tick 中，`1-tick` 閘門計 `+1.0`、`2-tick` 閘門每拍計 `+0.5`、**`rotation` 不計入平行度（`0.0`）**。
- **閒置率 `Idle%`**：每 tick 中「未執行邏輯閘門」的資料位元比例（正在旋轉的位元視為未推進邏輯運算，計入懲罰）。
- **第一維度收斂目標（`decay_c`）**：
  $$\text{score}_0 = \frac{\text{Idle\%} + 0.5 \cdot \frac{\text{rot\_penalty\_decay}}{T}}{\text{EffPar}}$$

### 4. 同條件三構型 `decay_c` 實測對照（`--iters 2000 --patience 500`, 皆 `Viol = 0`）

| Layout | `T_heur` | Tiles | STV | `1t-CX` | `2t-CX` | `Rot` | `OutRot` | `RotPen` | `EffPar` | `Idle%` | `Idl/Par` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`cross_island_8_25`**（routed） | **51** | 100 | **5100** | 62 | 50 | **55** | **10** | **2.46** | **4.76** | **68.1%** | **0.143** |
| **`corridor_10x10_8668`** | 67 | 100 | 6700 | 61 | 51 | 98 | 98 | 14.51 | 3.63 | 75.6% | 0.209 |
| **`corridor_18x6`** | 81 | 108 | 8748 | **74** | 38 | 126 | 126 | 14.78 | 3.00 | 81.0% | 0.270 |

> 說明：`corridor_18x6` 與 `corridor_10x10_8668` 雖可套用相同演算法，但因缺乏「島心免罰旋轉凹槽」，所有旋轉皆必須占用外部走廊（`OutRot = Rot`），在 2-step lookahead 與時間衰減懲罰下，外圍阻塞代價顯著高於 `cross_island_8_25`（`RotPen = 14.78 / 14.51` vs `2.46`）。

---

## 二、物理合法性驗證（補齊 `reviews/tactical_1217` 檢查項目）

### 1. 2D Stim + PyMatching 與 CircLS（`d=3` & `d=5`, `p=0.001`）
- **KOVAL-Q 1-Beat `2×2` Bell-Ancilla 拆層驗證（`tqec_3d/verify_kovalq_split_cx_d3_d5.py`）**：
  - 將所有 CX 拆成嚴格 qubit-disjoint 雙位元閘層（`d=3`: 122 TICK、`d=5`: 202 TICK）並重建 detectors：
  - **`basis = Z`（Control `Z_L`）**：`d=3` 得 `d_graph = 3, LER = 0.0018`（**PASS**）；`d=5` 得 `d_graph = 5, LER = 0.0001`（**PASS**，壓抑 `18×`）。
  - **`basis = X`（Target `X_L`, 統一 Z-order CX）**：`d=3` 得 `d_graph = 2, LER = 0.0161`、`d=5` 得 `d_graph = 3, LER = 0.0020`（因 `Z`-order CX 與垂直 `X_L` 產生平行 hook error，尚待為 `X`/`Z` 雙基底各自最佳化交錯排程）。
- **CircLS `seam=True` L-Turn（`1217/CircLS-main/` & `run_circls_lturn_verified.py`）**：已隨本次提交完整附上 `1217/CircLS-main/` 原始碼；5 組案例（含 `2×2` 障礙繞道與 `T-junction`）全數 `PASS_FULL_D3`（`d_graph = 3`, `LER = 0.0006–0.0014`）；加入內凹角 `idle` 位元測試亦維持 `d_graph = 3`。

### 2. TQEC 3D 時空解碼（`tqec 0.2.0`, `tqec_3d/`）
- **組合與分類（`verify_tqec_3d_combos.py`, `d=3` & `d=5`）**：
  - `standard_cnot_3d`、`lturn_corridor_3d`（轉角跨 `+1` 時間步 `ZXX→ZXZ`）、`lturn_with_idle_inner_corner_3d`、`h_flip_temporal_3d` 全數 **PASS**（`d_graph = 3, 5`）。
  - 同時間片 `z` 空間硬拐無翻轉（`invalid_boundary_mismatch_3d`）觸發 `TQECError`（**IMPOSSIBLE**）。
- **逐步鏈條擴展（`verify_chain_tqec_3d.py`, `p=0.001`）**：
  - Step 1 (`qubit-1x1-CNOT-1x1-qubit`)：`d=3 LER=0.0292` → `d=5 LER=0.0106`（`2.75×`）。
  - Step 2 (單側 `+ LturnOverIdle`)：`d=3 LER=0.0590` → `d=5 LER=0.0168`（`3.51×`）。
  - Step 3 (雙側 `LturnOverIdle-1x1-CNOT-1x1-LturnOverIdle`)：`d=3 LER=0.0808` → `d=5 LER=0.0282`（`2.87×`），無連鎖掉碼距。
- **高碼距掃描（`sweep_distance_to_15.py`, `d=3..15`, 固定 `z=0..4`, `p=0.004`）**：四組構型於 `d=5→15` 均穩定平行下降，結果繪於 `tqec_3d/ler_vs_distance_d3_to_d15.png`。

### 3. 誠實邊界聲明與時鐘域對照（對齊 `reviews/tactical_1217/README_ZH.md`）
- **時鐘域區分**：本工具包的 SAT / 啟發式 `tick` 屬於抽象排程拍（`1-tick 2×2`、標準 `2-tick` 走廊、`2-tick` 旋轉、`1-tick H`），尚未與實體輪數（`KOVAL-Q` `1 beat = d cycles`、`ROTATE_2_tick` Balanced `d+3` / Sequential `2d+2` 輪）做統一實體時鐘換算；`ROTATE_2_tick` 亦尚未完成 CNOT-level 實體 syndrome extraction 全驗證。
- **全電路範圍**：尚未將整條 `adder_n28` 51 拍連續多閘門轉場編入單一 28-qubit 3D 時空電路。
- **T 工廠與回饋**：T 工廠採抽象端口冷卻模型（`--factory-mode ports --tp 1`），不含蒸餾錯誤、工廠微架構與控制器古典回饋延遲（`mu=0`）。

---

## 三、Kissat SAT 自由度完全對標檢查表

`sat_encoder.py` 與 `heuristic_upper_bound.py` 共用完全相同的 `placements/layouts.py` 與 `core/physical_rules.py`：
1. **CNOT 候選**：同時開放 `1tick_2x2`（含 CircLS 合法 `1×1` L-turn 延伸，按 `(ctrl_ori, tgt_ori)` 輪詢取樣）與 `2tick_corridor`（`len >= 1` 嚴格非直連）。
2. **旋轉自由度**：`cross_island_8_25` 已設 `allow_outer_rot=True`（所有 28 顆位元皆可借用島心或外圍走廊空格進行 `2-tick` 旋轉，且嚴格排除 `M` 工廠格）。
3. **`H` 閘與初始朝向**：`--h-ticks 1` 同步翻轉 `ori (0↔1)`；`--phase B` 開放除 `anchor_qubit=0` 外所有位元於 `t=0` 自由優化初始朝向。
4. **工廠與互斥**：預設 `--factory-mode ports --factory-count 4 --tp 1`，嚴格逐拍逐格 tile-disjoint 與 port-cooldown，經 `core/auditor.py` 驗證 `Viol = 0`。
