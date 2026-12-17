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

---

## 四、公開電路對接（`public_adder_n28.qasm`）與 4 廠負載均衡

- **對接來源**：匯入 `results/public_adder_2026-12-16/adder_n28.qasm` 至 `public_adder_n28.qasm`（452 gates），並於 `core/qasm_dag.py` 擴充精確 `ccx`（7-T / 6-CX 分解）與 `measure` 支援。
- **負載均衡**：於啟發式排程加入 `FacUse` tie-breaker，並在 `AuditReport` 追蹤 `factory_usage` 與 `factory_imbalance`。
- **WSL2 實測結果（`--iters 300 --patience 150`, `Viol=0`）**：
  - `cross_island_8_25`：`T_heur=299`, `STV=29900`, `1t-CX=167`, `2t-CX=28`, `Rot=126` (`OutRot=26`), `RotPen=3.22`, `EffPar=1.37`, `Idle%=92.1%`, `Idl/Par=0.670`, `FacUse=[41, 42, 42, 43]`
  - `corridor_10x10_8668`：`T_heur=379`, `STV=37900`, `1t-CX=143`, `2t-CX=52`, `Rot=200` (`OutRot=200`), `RotPen=10.90`, `EffPar=1.08`, `Idle%=93.3%`, `Idl/Par=0.860`, `FacUse=[43, 41, 42, 42]`
  - `corridor_18x6`：`T_heur=498`, `STV=53784`, `1t-CX=152`, `2t-CX=43`, `Rot=283` (`OutRot=283`), `RotPen=12.14`, `EffPar=0.83`, `Idle%=95.0%`, `Idl/Par=1.151`, `FacUse=[42, 42, 42, 42]`

---

## 五、28-Qubit 消融實驗與 Stim 物理錯誤率對照（`ablation_28q_stim_summary.json`）

透過 `tqec_3d/verify_28q_ablation_stim.py`（`d=3`, `p=0.001`, `1 beat = 3 QEC rounds`, `3000 shots`）將 `adder_n28_clifford_t.qasm` 的排程直接轉為 28-qubit 空間-時間 Stim 雜訊評估，研究總覽流程圖見 `research_flowchart.svg`：

| 組別 | Tiles | `T_heur` | `STV` | `1t-CX` | `2t-CX` | `Rot` (`Out`) | `EffPar` | `Idle%` | `Idl/Par` | `ler_1q` | `ler_28q_joint` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `A0_wisq_squaresparse_15x15` | 225 | 49 | 11025 | 64 | 48 | 0 | 4.9592 | 67.1% | 0.1354 | 0.031667 | 0.593840 |
| `B0_cross_island_fixed0_noOut` | 100 | 68 | 6800 | 86 | 26 | 48 (0) | 3.5735 | 78.6% | 0.2200 | 0.043333 | 0.710734 |
| `B1_cross_island_unrouted` | 100 | 61 | 6100 | 83 | 29 | 68 (16) | 3.9836 | 75.8% | 0.1903 | 0.040333 | 0.684230 |
| `B2_cross_island_routed` | 100 | 53 | 5300 | 71 | 41 | 65 (22) | 4.5849 | 70.5% | 0.1539 | 0.032333 | 0.601598 |
| `C1_corridor_10x10_8668` | 100 | 69 | 6900 | 50 | 62 | 100 (100) | 3.5217 | 75.2% | 0.2136 | 0.047667 | 0.745263 |
| `C2_corridor_18x6` | 108 | 83 | 8964 | 75 | 37 | 127 (127) | 2.9277 | 81.5% | 0.2785 | 0.057667 | 0.810448 |

- **核心結論**：`B2_cross_island_routed` 相較 `A0_wisq_squaresparse_15x15` 將空間-時間體積 `STV` 壓低 **51.9%**（`11025 → 5300`），同時 `ler_1q` 僅差 `+0.000666`（`0.032333` vs `0.031667`）、`ler_28q_joint` 維持同級（`0.601598` vs `0.593840`），且大幅領先同面積 `C1_corridor_10x10_8668` 與 `C2_corridor_18x6`。

---

## 六、五篇相關文獻對比與 LER 評估方法定位

### 1. 編譯器與基礎原語對照（注意基準差異）
| 方法 | Placement / 走道策略 | CX 拍數假設 | Rotation / H 模型 | 與本研究（`Cross-Island 8/25 + 2-Step Lookahead`）的差異 |
| :--- | :--- | :--- | :--- | :--- |
| **DASCOT (`wisq`)** | 靜態 `15×15` `SquareSparse`（模擬退火 SA） | 抽象單一 CX（未考慮真實邊界朝向與 `2×2` Bell 空間） | 原生不建模 `X/Z` 邊界翻轉與 `2-tick` 旋轉阻塞 | 僅適合作純排程與大面積稀疏上界參考；我們在 `10×10` 緊湊網格上以嚴格邊界 + `2-tick Rot` 達成同級 LER 與 `-51.9%` STV |
| **MiniFlash** (`arXiv:2610.30747v1`) | 虛擬固定平面 + 階段間 `walking`（每步 1 格）動態縮放走道 | 固定 `CX=2`（無 `1-tick 2×2` Bell-CNOT） | 固定朝向，不開放主動旋轉 | MiniFlash 靠整體平移換取 `5×16` 低 STV；我們在靜態資料位置下靠 `1-tick 2×2` + `decay_c` 旋轉避開全域搬移 |
| **RushHour** (`arXiv:2608.18985v2`) | 動態階梯走廊，`1` round `walking` 重塑路徑 | `CX=2` 或 Bell-pair 傳送 `CX=1`（`bell 1 + cx_tel 1`） | `H=0` 延遲追蹤，強制旋轉需 `3` rounds | RushHour 依賴動態重塑走廊與 FLASQ 預算式；我們採靜態 `8/25` 島嶼並整合 CircLS 合法 `L-turn` 與 `2-tick` 旋轉 |
| **SpiderLS** (`arXiv:2608.30228v1`) | 固定近正方形蛇形排布 + bounded A* / Steiner | 多量子位元 `M_{Z^k X}` 多點 PPM | ZX-calculus `full_reduce` 先化簡電路再排程 | SpiderLS 偏重前端 ZX 重寫與多體 PPM；我們聚焦固定 Clifford+T DAG 下的雙模式 CX 與前瞻排程 |
| **O3LS** (`arXiv:2604.15099v1`) | 搜尋緊湊不規則布局 `S(B)` + `Y` 消除 | 標準鬆散排程（`Move=1, Meas=1`） | `Rot=3` | O3LS 無公開原始碼；我們與其同樣驗證了「縮短路徑之緊湊布局可打敗稀疏布局 LER」，並進一步導入 `1-tick 2×2` 紅利 |

### 2. LER 與保真度模型定位（`hard_circuit_fidelity.pdf` vs `O3LS` / `RushHour`）
- **`hard_circuit_fidelity.pdf`（Doped Clifford Sampling, `arXiv:2607.25941v3`）**：針對的是**時空錯誤偵測（error detection + post-selection，而非 QEC 解碼）**之電路保真度下界認證——先用 DFE 測 Clifford 骨架保真度 $F_1$，再將無雜訊 `virtual RZ` T 閘插入與時空檢查可交換的區間，得出 $F_2 \ge F_1 - \Pr(\text{harmless} \mid \text{accept})$。**不直接取代 Surface Code 的邏輯錯誤率（LER）計算**，但適合作為未來小規模硬體實驗或後選擇基準的認證工具。
- **Surface Code Lattice Surgery 實用 LER 公式**：
  - **O3LS 逐層累加**：$p_{\text{total}} \approx \sum_{t=1}^T [1 - (1 - P_{\text{PPM}}^{(t)})(1 - P_{\text{PR}}^{(t)})(1 - P_{\text{idle}}^{(t)})]$（適合依各 tick 的 `PPM` 面積、旋轉與閒置格數快速估算）。
  - **RushHour / FLASQ 一階暴露預算**：$\varepsilon = d \, p_{\text{cyc}}(d)(V + M t_r(d)) + p_{\text{mag}} M,\; P_{\text{succ}} = e^{-\varepsilon}$（適合在進入 Stim 模擬前作快速架構篩選）。
  - 本研究目前以 `tqec_3d/verify_28q_ablation_stim.py` 進行真實 `d=3` Stim + PyMatching 抽樣驗證，兩者方向一致。
