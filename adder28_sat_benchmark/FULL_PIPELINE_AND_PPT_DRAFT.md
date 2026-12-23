# Cross-Island 8/25 + 2-Step Lookahead + Exact SAT 完整建置與 PPT 講稿總覽

> 用途：供共同作者與另一位 AI 協同潤稿後生成最終 PPT。所有數據皆取自專案實測紀錄（分支 `research/2026-11-16-problem-driven`）。

---

## 一、 完整建置流程與未入 PPT 之 Fault 驗證細節

1. **物理原語與 TQEC/Stim 驗證（起點：`1217/tactical_phase1_2026-12-16/` & `adder28_sat_benchmark/tqec_3d/`）**
   - **`1-tick 2×2` Bell-CNOT**（`KOVAL-Q`, `arXiv:2604.12560v1`）：雙邏輯位元 Bell ancilla，需完整 `2×2` 區塊（非 L 型、6 段交替邊界、6 個角點）。`Q0=(2,0)` 藍 Z 邊做 $M_{XX}$、`Q3=(0,2)` 紅 X 邊做 $M_{ZZ}$，零延遲 Pauli frame 修正。
   - **非法候選淘汰**：`(0,1)`、`(2,3)` 邊界正交無法合併；`(3,2)` 違反 Func-SAT；`(3,1)` 同時違反 LS-SAT 與 FT-SAT；`1×2` ancilla 單區厚度降至 $d/2<d$ 違反 FT-SAT。
   - **`CircLS` 合法 L-turn 修正**（`arXiv:2608.23819v1`）：`2×2` 接力 `1×1` 走廊轉彎（含 `idle@inner corner`）以 `verify_chain_tqec_3d.py` 與 `sweep_distance_to_15.py` 驗證（`p=0.004`, 固定 `z=0..4`, `d=3..15`），確認無連鎖掉碼距（雙側串接 `d=3 LER=0.0808 → d=5 LER=0.0282`，`2.87×` 下降）。
   - **`2-tick` Rotation**（`1217/viz_rotate_2tick.html`, `arXiv:2612.18734v1`）：漸進式旋轉將傳統 `3-tick` 壓縮，需交錯 6-layer CNOT 排程以防止 dividing path hook error 降低 $d_{\text{eff}}$。
   - **獨立稽核（`core/auditor.py`）**：強制 DAG 因果、單 qubit 互斥、逐格 tile-disjoint、`2-tick` 走廊 `len >= 1`（禁 0 走廊直連）、`H` 閘翻轉 `ori (0↔1)`、工廠埠冷卻鎖，全程 `Viol = 0`。
2. **基準電路與對照組**
   - `adder_n28_clifford_t.qasm`（28q, 243 gates, 112 CX, 98 T/Tdg, 33 H）
   - `public_adder_n28.qasm`（28q, 452 gates, `ccx` 精確 7-T/6-CX 分解，4 廠負載均衡 `FacUse=[41,42,42,43]`）
   - 同步接入同學冷埠 10 步製備／首次失敗重試／CX 提早製備開關（`heuristic_upper_bound.py`, Commit `bb3861a`）：`default=48`、`cold 10t=255`、`cold 10t + 1st-fail=265`（皆 `Viol=0`，緊貼理論吞吐下限 `98/4×10=245`）。

---

## 二、 PPT 表格變數定義表（僅列 PPT 出現項）

| 變數 | 意義與計算方式 | 越低/高越好 |
| :--- | :--- | :---: |
| `Tiles` | 晶片總邏輯格數（`10×10=100`, `15×15=225`, `18×6=108`） | 越低越好 |
| `T` / `T_heur` / `T*` | 總執行拍數（啟發式上界 / Kissat SAT 證明之精確最優下界） | 越低越好 |
| `STV` | Space–Time Volume = `Tiles × T` | 越低越好 |
| `1t-CX` / `2t-CX` | `1-tick 2×2` Bell-CNOT 次數 / `2-tick 1×1` 走廊 CNOT 次數 | 視擁塞平衡 |
| `Rot` / `RotBlk` | 2-tick 旋轉總次數 / 總阻塞 tile-ticks（`2 × Rot`） | 越低越好 |
| `Idl/Par` | `avg_idle_rate / avg_eff_parallelism`（排除島心 `rot_center_tiles`） | 越低越好 |
| `AncLen` | 所有 CX + T 之平均 ancilla 路徑格數（O3LS 核心指標） | 越低越好 |
| `O3LS d=9` | O3LS 逐層累加 $p_{\text{total}}$（Stim+PyMatching `p=0.001, 1M shots`） | 越低越好 |
| `vs wisq` | 相對 `15×15 SquareSparse` 的 `O3LS d=9` 錯誤率比值 | 越低越好 |
| `Stim d=3/5` | 28q 全電路 `rotated_memory_z` 單 patch LER（`p=0.001, 3000 shots`） | 越低越好 |
| `FLASQ d=13` | RushHour/FLASQ 一階暴露預算 $1 - e^{-\varepsilon(d)}$ | 越低越好 |
| `Viol` | 物理硬約束違規數（全數必須為 `0`） | 必須 `0` |

---

## 三、 `AutoBraid`、`Idl/Par` 與 HEU 串聯機制

1. **為何採用 `AutoBraid` 譜聚類？**
   - `28! ≈ 3.05×10^29` 排列空間無法盲搜。借鑑 `AutoBraid`（MICRO 2021），先以電路互動頻率建圖並用 Laplacian Fiedler 向量將 28 顆 qubit 切成 4 群對應 4 座島嶼，再依角色指派（低旋轉需求進單邊格、高 T 需求靠四角工廠）。
2. **為何用 `Idl/Par` 取代單看 `T` 或 O3LS 代理？**
   - `Idl/Par = (每拍資料位元閒置率) / (每拍有效平行度，2-tick 算 0.5/拍)`，**且排除只能用於旋轉的島心格 `rot_center_tiles`**。它同時懲罰「旋轉造成的暫時阻塞」與「走廊塞車導致的序列化」，比單純縮短 `T` 更能逼出高平行、低 LER 的布局。
3. **HEU（`heuristic_upper_bound.py`）如何把三件事串在一起？**
   - **步驟 1（Mapping）**：`AutoBraid` 譜聚類初始化 → 微秒級代理 **Tabu-SA**（5 項代價：$C_{\text{dist}}, C_{\text{rot}}, C_{\text{bell}}, C_{\text{cong}}, C_T$ ＋ 5 種領域移動算子）篩出多樣化 Elite Pool（Top-15）。
   - **步驟 2（2-Step Lookahead Routing + `decay_c`）**：對 Elite Pool 候選呼叫凍結排程器，每步評估「當下旋轉是否會損及下一步平行度與 DAG 深度」，並對外圍旋轉套用時間衰減懲罰 `1/N / (1+log1p(t))`（島心旋轉 0 懲罰），將真實 `Idl/Par` 回饋選出最佳布局。
   - **步驟 3（LNS 局部精修）**：抽出 6 顆擁塞熱點位元做局部交換，寫入 `optimized_cross_island_mapping.json`（`8/25`：`Idl/Par 0.1539 → 0.1304, T_heur 53 → 48`；`10×10`：`0.2265 → 0.1665, T_heur 71 → 58`）。
   - **完整 A/B 消融結論**：拔除代理 Tabu-SA 惡化最劇（`8/25` `Idl/Par +0.0270, T +5`）；拔除 AutoBraid 或領域算子各惡化 `+0.0079~+0.0111`（`T +2`）。

---

## 四、 `Cross-Island 8/25` 設計目的、優勢與弊端

- **設計目的**：用最小面積（`4×5×5 = 100 tiles`）同時提供「**島心內部旋轉緩衝**」與「**寬敞十字主幹道展開 `2×2` Bell-CNOT**」。
- **為何明顯優於 `18×6` 與 `10×10`？**
  - **`18×6` 崩盤主因（`T=83, STV=8964, Rot=127, OutRot=127`）**：狹長走道沒有內部旋轉空間，**所有 127 次旋轉全部擠在唯一外圍走道上擋路**，導致 `Idle%` 高達 `81.5%`、`O3LS d=9` 惡化至 `4.35e-3`（比 `15×15 wisq` 還爛 `24.3%`）。
  - **`10×10` 長廊（`T*=46, Rot=137`）**：雖然面積同為 `100` tiles，但缺乏固定島心，旋轉次數是 `8/25` 的 **3.9 倍**。
  - **`8/25` 優勢（`T*=40, Rot=35, OutRot=0`）**：`12` 角位元 + `8` 挖空旁位元 = **`20` 格雙邊暴露免旋轉**；剩餘 `8` 中央邊格共用 `4` 座島心，**外圍走廊旋轉歸零**；中央十字主幹道專走 `1-tick 2×2` CX（61 次），外環走廊專走 `2-tick` 繞道 CX（51 次）。
- **誠實弊端**：
  1. 兩組 `adder_n28` 之免旋轉位元數 $N_{\text{noneed}} \in \{0, 1\} < 8$，故 **不可完全關閉這 8 顆中央邊格的旋轉**（否則必定 UNSAT）。
  2. 若切換到 4 座冷埠 10 步製備，T 廠吞吐瓶頸（`245` 拍）會蓋過 CX 優化紅利。

---

## 五、 旋轉固定於島心的兩大核心好處

1. **LER 與解碼器負擔大幅降低**：
   - `8/25` 全場 `35` 次 `2-tick` 旋轉 100% 鎖定在 `4` 座島心 `(2,2)=7, (2,7)=9, (7,2)=10, (7,7)=9`，**0 次入侵通行走廊**。
   - 實體解碼器僅需針對固定 8 個中央邊格追蹤 `2-tick` 交錯 CNOT hook-error 邊界，不需全圖動態追蹤任意位置旋轉。
2. **SAT 搜尋空間與複雜度斷崖式下降**：
   - 直接消除 `20` 顆位元的 `rot_vars` 與相關互斥子句，讓 Kissat 不再浪費時間在無意義的外圍旋轉衝突上。

---

## 六、 專章：SAT 複雜度降階全過程（從全 TIMEOUT 到 `T*=40`）

1. **問題爆發**：最初 Phase B 在 `T=64`（二分搜尋中點）與 `T=53/69/83` 全數 `TIMEOUT (1800~3600s)`，`vars=1.34M~2.73M`，`2^28 ≈ 2.68×10^8` 種自由初始朝向。
2. **精準抓 Bug（非盲調）**：
   - 將 `heuristic_upper_bound` 的 `T=53` 正解逐條代入 `4,051,262` 條子句，**抓出唯一衝突 `(1, [1])`**：`sat_encoder.py` 誤鎖 `anchor_qubit=0` 朝向為 `1`（在四角非對稱 T 廠下並非真對稱）。
   - 移除後執行 `623` 輪 Unit Propagation 實測 **`assigned=789,416/1,340,191, conflict=False`**，100% 證實編碼零 Bug，純粹是搜尋空間過大。
3. **`--tight-sat` 降階組合（保留所有繞道路徑不剪枝，改 A* 排序）**：
   - **動態偵測中央邊格**（零硬編碼，上下或左右同時被堵死且鄰接島心）：精準抓出 8 顆 `[1,3,4,9,12,15,23,25]`，初始朝向由 **$2^{28}$ 砍至 $2^8=256$**；加 `--seed-heur-oris` 直接收斂為 **$1$**。
   - **`max_t_paths = 4`**：1-to-1 對應四角 T 廠。
   - **`2-tick CX` 並發基數約束**（Sinz sequential counter）：每拍 `<= 5`，全場 `==5` 至多 `1` 次、`>=4` 至多 `13` 次。
   - **確定性有用旋轉**：禁連續重複旋轉與最後需朝向閘門後的空轉。
   - **`--search descending` ＋ 5 分鐘即時進度輸出**（移除 `-q`）。
4. **最終突破結果**：
   - **`cross_island_8_25`**：`T=40 SAT (395.99s)`、`T=39 UNSAT (387.19s)` → **Exact `T*=40` (`STV=4000`, `Rot=35`, `Viol=0`)**。
   - **`corridor_10x10_8668`**：`T=46 SAT (48.83s)`、`T=45 UNSAT (11.77s)` → **Exact `T*=46` (`STV=4600`, `Rot=137`, `Viol=0`)**。

---

## 七、 綜合排名總表（LER & STV，供 PPT 最終頁直接取用）

*(環境：`adder_n28_clifford_t.qasm`, `p=0.001`, Stim 1.16 + PyMatching 2.4)*

| 排名 | 組別 | Tiles | `T` | `STV` | AncLen | O3LS `d=9` | vs `wisq` | Stim `d=5` | FLASQ `d=13` |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1** | **`SAT_cross_island_8_25_T40`** | **100** | **40** | **4000** | **6.91** | **`2.4429e-03`** | **`0.6978×` (-30.22%)** | **`0.005333`** | **`1.9326e-04`** |
| **2** | `SAT_corridor_10x10_T46` | 100 | 46 | 4600 | 6.54 | `2.6809e-03` | `0.7658×` (-23.42%) | `0.005000` | `2.0254e-04` |
| **3** | `Heur_cross_island_8_25` | 100 | 48 | 4800 | 7.00 | `2.7149e-03` | `0.7755×` (-22.45%) | `0.006333` | `2.0386e-04` |
| **4** | `Heur_corridor_10x10` | 100 | 59 | 5900 | 6.20 | `2.8529e-03` | `0.8149×` (-18.51%) | `0.008333` | `2.0925e-04` |
| **5** | `Base_wisq_squaresparse_15x15` | 225 | 49 | 11025 | 10.67 | `3.5009e-03` | `1.0000×` | `0.009667` | `2.3451e-04` |
| **6** | `Base_corridor_18x6` | 108 | 83 | 8964 | 8.61 | `4.3529e-03` | `1.2434×` (+24.34%) | `0.012333` | `2.6773e-04` |

*(註：`SAT_cross_island_8_25_T40` 之 `Stim d=3 (1q)=0.032333` 與 `15×15 wisq` 的 `0.031667` 持平，但省下 **63.7% STV**。)*

---

## 八、 表格精修與數據採信規範

1. **過濾無效舊數據**：移除／停用無法復現之舊版啟發式 `46t` 紀錄（`STV=4600`, `Rot=43`）；主文、圖表與綜合排名一律採信**可復現之實測結果**：
   - `Heur_cross_island_8_25`：`T=48`, `STV=4800`, `Rot=49`, `Idl/Par=0.1304`, `AncLen=7.00`, `O3LS d=9 = 2.7149e-03`, `Stim d=5 = 0.006333`, `Viol=0`
   - `SAT_cross_island_8_25_T40`：`T*=40`, `STV=4000`, `Rot=35`, `OutRot=0`, `AncLen=6.91`, `O3LS d=9 = 2.4429e-03`, `Stim d=5 = 0.005333`, `Viol=0`
   - `SAT_corridor_10x10_T46`：`T*=46`, `STV=4600`, `Rot=137`, `AncLen=6.54`, `O3LS d=9 = 2.6809e-03`, `Stim d=5 = 0.005000`, `Viol=0`
   - `placement_for_adder_transferrable/old_verify_outputs/`（`2×1_47t`, `2×2_45t`, `6×5_46t`）屬前期過渡版本，不混入最終排名表。
2. **PPT References 頁補遺**：補齊右側主幹三篇核心文獻：`KOVAL-Q (arXiv:2604.12560v1)`、`CircLS (arXiv:2608.23819v1)`、Sequential Gradual `2-tick` Rotation (`arXiv:2612.18734v1`)。

---

## 九、 結論（Conclusion）與雙主幹介面總結

本研究建構一套雙軌互補的容錯量子編譯與驗證流程（共享基準 `adder_n28`）：
- **左側主幹（T-Supply 主導區）**：在冷埠 `10` 步製備與首次失敗重試下，證明 Magic State 供應佔據關鍵路徑 **`73%`**（理論吞吐下限 `98/4 × 10 = 245` 拍），透過與前導 `CX` 重疊的提早製備機制與 5-lane Verilog RTL 控制器閉環驗證（`108,452` 邊界 0 錯誤），於 `adder_n28` 省下 `64–84` 拍（重試規則下省 `86–218` 拍；雙端暫存器仍省 `128` 拍）。
- **右側主幹（CX / Routing 主導區）**：在供應充足體制下，提出 **`Cross-Island 8/25`** 稀疏島嶼架構搭配 **`AutoBraid` 譜聚類 + 2-Step Lookahead** 與 **`--tight-sat` 降階編碼**，將所有 `2-tick` 旋轉鎖定於島心（`OutRot=0`），不僅以 Kissat 證明實體路由精確下界 **`T*=40` (`STV=4000`, `Viol=0`)**，相較 `15×15 wisq SquareSparse` 更省下 **`63.7% STV`**、`O3LS d=9` LER 降低 **`30.22%`**、`Stim d=5` 降低 **`44.8%`**、`FLASQ d=13` 降低 **`17.6%`**，並通過 `d=3..15` TQEC/Stim 驗證確認無掉碼距。

---

## 十、 Next Steps（跨電路泛化與延伸路線）

1. **跨電路泛化驗證（`5×5` / `8/25` 島式擴展）**：以 **`5×5 (8/25)` 島式型態直接拼合擴展**，相鄰島嶼中央恰好自然形成 **`2` 格寬的連續走廊**（同時容納 `1-tick 2×2` Bell-CNOT 與 `2-tick 1×1` 繞行路徑），整體 Patch 使用效率逼近 **`1/3`**。
2. **Clifford 吸收與多體量測路線（對齊 `MiniFlash`）**：主文不討論 `MiniFlash`；未來若針對 `CX` 與 `T` 各自交替成為瓶頸的通用大規模電路，可借鑑 **`MiniFlash`** 的 Clifford 吸收與多體量測思路作為獨立擴充方向。

---

## 十一、 工具包與文獻總表（PPT References 第一頁）

| 文獻 / 工具包 | 對應流程圖位置 | 核心用途與採用範圍 | 專案路徑 / 狀態 |
| :--- | :--- | :--- | :--- |
| **`DASCOT`** (`arXiv:2311.18042v3`) | 共享基準 / 左側主幹 | 基礎格子圖模型、路由與成本定義 | 共享基準（`adder_n28`） |
| **`Litinski`** (`Quantum 3, 128, 2019`) | 共享基準 | Lattice surgery 週期定義與 Clifford frame | 理論基準 |
| **`O3LS`** (`arXiv:2604.15099v1`) | 右側主幹 / LER 評估 | `O3LS d=9` 逐層累加錯誤率指標 | LER 基準 |
| **`AutoBraid`** (MICRO 2021) | 右側主幹 Mapping | 譜聚類 / Laplacian Fiedler 向量 4 島分群 | `1217/Autobraid-master/` |
| **`KOVAL-Q`** (`arXiv:2604.12560v1`) | 右側主幹 Primitive | `1-tick 2×2` Bell-CNOT 物理原語 | `1217/cnot2x2.html` |
| **`CircLS`** (`arXiv:2608.23819v1`) | 右側主幹 FT 驗證 | 合法 L-turn（`2d+2` 接縫 + 切角 + Hook-Benign） | `1217/CircLS-main/` |
| **Gradual `2-tick` Rot** (`arXiv:2612.18734v1`) | 右側主幹 Primitive | `2-tick` 漸進式旋轉原語與排程規則 | `1217/viz_rotate_2tick.html` |
| **`Kissat` SAT Solver** | 右側主幹 Bound 認證 | `--tight-sat` 精確下界證明（`T*=40 / 46`） | `adder28_sat_benchmark/` |
| **`MiniFlash`** (Extension) | Appendix / Next Steps | Clifford 吸收多體量測（不入主文） | `1217/pdfs/MiniFlash-main/` |
| **`wisq`** (`qqq-wisc/wisq`) | 左側主幹（同學負責） | 原生路由器補丁與開發電路基準 | `1217/wisq-main/` |

---

## Appendix：SAT 與 HEU 完整實作技巧與演算法細節總覽

### A.1 `sat_encoder.py` 與 `run_experiment.py`（Kissat Exact SAT 工程技巧）
1. **串流 DIMACS 寫檔（`StreamingCNFWriter`）**：以 1 MB 緩衝區邊產生邊寫入磁碟，頂端預留 64 bytes 空白註解，結束時 `seek(0)` 回寫 `p cnf <vars> <clauses>`，避免千萬子句在 Python list 中引發 OOM。
2. **混合 AMO 編碼（`add_amo`）**：當變數數 $n \le 5$ 時使用 pairwise $-\!x_i \lor -\!x_j$；$n > 5$ 時自動切換為 Sinz sequential counter（線性 $O(n)$ 變數與子句）。
3. **可複用指標的 Sinz 基數計數器（`add_sinz_at_most_k`）**：在每一拍 $t$ 對所有活躍 `2-tick CX`（含前一拍延續與本拍新啟動）建置單一 $K=5$ 計數器，同時 (a) 強制每拍 `<= 5` 並發，(b) 直接免費輸出 `ge4[t] = s[n-1][3]` 與 `ge5[t] = s[n-1][4]` 兩組指標位元，再由兩座全域計數器分別限制 `sum_t ge5[t] <= 1` 與 `sum_t ge4[t] <= 13`。
4. **ASAP + ALAP 雙向時間窗剪枝**：每道閘門僅在 `t ∈ [op.asap, T - op.rem_ticks]` 建立 `x_vars`，搭配單調遞增 `done_by[gid, t]` 與 `start_at[gid, t]` 彙總變數表達 DAG 因果。
5. **零硬編碼中央邊格偵測（`detect_central_edge_qubits`）**：透過檢查 `(r±1, c)` 或 `(r, c±1)` 是否同時被資料位元／工廠佔據且緊鄰 `rot_center_tiles`，精準辨識 8 顆中央邊格 `[1,3,4,9,12,15,23,25]`；其餘 20 格不建 `rot_vars` 並鎖定 `ori(q, 0)`，將初始朝向空間由 $2^{28}$ 砍至 $2^8=256$（搭配 `--seed-heur-oris` 收斂至 $1$）。
6. **確定性有用旋轉守衛**：依各 qubit 最後一道需朝向閘門之 `t_hi` 截斷尾端旋轉窗，並加入 `(-rot(q, t), -rot(q, t+2))` 禁止連續兩次冗餘旋轉。
7. **假對稱修復與 Unit Propagation 驗證**：早期 Phase B 誤鎖 `anchor_qubit=0` 為 `1`，經逐條掃描 `4,051,262` 條子句定位唯一衝突 `(1, [1])`；解除後執行 `623` 輪純 Python Unit Propagation 達 `assigned=789,416/1,340,191, conflict=False`。
8. **保留繞道路徑 + A* 優先排序**：不剪除 `1-tick 2×2` 與 `2-tick` 繞道候選（`max_2tick_paths=8`, `max_t_paths=4` 對應 4 廠），依 `(長度, 轉彎數)` 由短到長排列變數編號，使 CDCL 在無衝突時優先試短路徑、擁塞時自動退向外環繞道。
9. **搜尋與監控（`run_experiment.py`）**：支援 `--search descending`（自 `T_heur` 由高到低遞減，遇 `UNSAT`/`TIMEOUT` 即停）、80% RAM 安全中斷（`MEMOUT`）、JSON 即時 checkpoint 續跑、移除 Kissat `-q` 改由背景執行緒每 `300s` 印出即時 `conflicts / decisions / remaining variables`。

### A.2 `optimize_routed_placement.py` 與 `heuristic_upper_bound.py`（HEU 工程技巧）
1. **拓撲預計算表（`precompute_topology`）**：預先以 BFS 建立 $28\times 28$ 走廊最短距離矩陣、`2×2` Bell 區中心距離 `bell_dist`、至最近工廠距離 `t_dist`、單邊格集合與象限／島嶼分區。
2. **AutoBraid 式 Fiedler 譜聚類初始化**：對 `decay=0.94` 加權互動圖加上 $10^{-4}(1-I)$ 正則項確保連通，取 Laplacian 第二與第三小特徵向量排序，依蛇形象限分群並把低旋轉需求位元填入單邊格、高 T 需求位元填入近工廠雙邊格。
3. **五項式代理模型與 Tabu-SA**：$\mathcal{L}_{\text{surr}} = 1.0 C_{\text{dist}} + 2.5 C_{\text{rot}} + 0.35 C_{\text{bell}} + 0.4 C_{\text{cong}} + 0.6 C_T$；自動校準初始溫度 $T_0$（平均劣化增量 / `0.22`）、幾何降溫 `0.9992`、Tabu list 長度 `10`、停滯 `1500` 步觸發 Reheating 並從多樣化 Elite Pool（Hamming 距離 $\ge 4$, 上限 `15`）重啟。
4. **五種領域專屬移動算子**：Interaction-Pull（30%）、Boundary-Role Swap（25%）、Cross-Island Balance（20%）、T-Affinity Swap（15%）、Random Jitter（10%）。
5. **時間衰減旋轉懲罰（`decay_c`）與 LNS 熱點精修**：外圍旋轉按同 qubit 第 $N$ 次套用 `1/N / (1 + log1p(t))`（島心 `0` 懲罰），搭配 2-step lookahead 判斷「等待 1 拍是否優於旋轉 2 拍」，最終由 `LNS` 挑選前 6 顆熱點位元做局部交換精修。
6. **冷埠 10 步製備與首次失敗重試（可選開關）**：保留預設 `tp=1`，新增 `cold_prep_ticks`、`first_attempt_reject`、`early_prep_on_cx`，僅從 `gate_cands[t_gid]` 內**可達工廠埠（reachable ports）**分配冷埠以避免死鎖。
