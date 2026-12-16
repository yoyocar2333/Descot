# KOVAL-Q 1-Beat CNOT（Fig. 13b）2D Stim + PyMatching 實測與邊界失敗階段記錄

> 驗證腳本：`experiments/tactical_phase1_2026-12-16/verify_kovalq_2d_stim.py`  
> 實驗環境：`Stim 1.16.0` + `PyMatching 2.4.0`，Rotated Surface Code `d = 3`（`4×4` 邏輯格點，共 `12×12 = 144` data qubits），電路級雜訊 `p = 0.001`，每組 `10,000` shots。  
> 統一色碼規範：**紅色 = X-boundary**（邊界為 weight-2 X 穩定子，合併時測 $M_{ZZ}$）；**藍色 = Z-boundary**（邊界為 weight-2 Z 穩定子，合併時測 $M_{XX}$）。

---

## 一、 與先前 `cnot_1beat_surface_code_d3` 的誠實差異說明

- 先前 [verify_primitives_stim.py](file:///C:/Users/USER/Desktop/Descot-research-2026-12-16-problem-driven/experiments/tactical_phase1_2026-12-16/verify_primitives_stim.py) 中的 `cnot_1beat_surface_code_d3` 僅為簡化版 **1D 條帶檢查**（在 `3×12` 網格上量測 `patch_checks(0, 5, "X") + patch_checks(9, 11, "Z")`），並非完整 2D `4×4` 雙邏輯位元 Bell-Ancilla 構型。
- 本次新建的 [verify_kovalq_2d_stim.py](file:///C:/Users/USER/Desktop/Descot-research-2026-12-16-problem-driven/experiments/tactical_phase1_2026-12-16/verify_kovalq_2d_stim.py) 完整實作 KOVAL-Q（arXiv:2604.12560v1, Fig. 13a & 13b）的 **2D `4×4` 幾何與穩定子演化**：
  1. 固定 `Q_0 = (2,0)`（Target，左/右為 Z 藍邊界、上/下為 X 紅邊界）。
  2. 固定中央 `2×2` Bell-Ancilla = `(1..2, 1..2)`（完整正方形、順時針 6 段交替邊界、無 L 型凹陷）。
  3. `begin` 階段：上半部 `(1, 1..2)` 初始化為 $|+\rangle$（`RX`），下半部 `(2, 1..2)` 初始化為 $|0\rangle$（`R`），滿足 $X_1 X_2 = +1$、$Z_1 Z_2 = +1$。
  4. `merge` 階段（1 Beat = $d$ cycles）：同時執行 $M_{XX}^a$（`Q_0` 與 `Anc (2,1)` 左側 Z 藍邊界）與 $M_{ZZ}^b$（`Q_3` 與 `Anc (1,2)` 頂側 X 紅邊界），並包含 `(5,2)` 270° 凹角處的 weight-3 X 穩定子。
  5. `end` 階段：左欄 `(1..2, 1)` 執行破壞性量測 $M_Z^c$，右欄 `(1..2, 2)` 執行破壞性量測 $M_X^d$。
  6. 同時檢驗 **DEM 編譯確定性**、**`shortest_graphlike_error()` 碼距**、**PyMatching LER**，以及 **`Func-SAT` 糾纏功能**（輸入 $Q_3=|+\rangle, Q_0=|0\rangle$，驗證輸出是否形成 `ZZ=±1, XX=±1` 的 Bell 糾纏態）。

---

## 二、 `4×4` 幾何實測總表（固定 `Q_0 = (2,0)`）

| 測試構型 | `D2` 位置 / 方向 | `graphlike_distance` | PyMatching LER | `Func-SAT`（Bell 糾纏） | 實測結果與失敗階段 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`Fig13b_canonical_(0,2)_tbX`** | `(0,2)` `tb=X, lr=Z` | **`3`** | **`0.0014`** | **`ENTANGLED_BELL_OK (ZZ=1, XX=1)`** | **唯一通過所有檢查** |
| `Wrong_orient_(0,2)_tbZ` | `(0,2)` `tb=Z, lr=X` | **`1`** | `0.0240` | `FUNC_SAT_FAIL (ZZ=0, XX=-1)` | 碼距跌至 `d=1`、LER 暴增 17 倍 |
| `Candidate_(0,1)_tbZ` | `(0,1)` `tb=Z, lr=X` | — | — | — | **DEM 編譯失敗**（非確定性 observable） |
| `Candidate_(0,1)_tbX` | `(0,1)` `tb=X, lr=Z` | `3` | `0.0014` | `FUNC_SAT_FAIL (ZZ=0, XX=-1)` | 功能失敗（未產生 Bell 糾纏） |
| `Candidate_(2,3)_lrZ` | `(2,3)` `tb=X, lr=Z` | **`1`** | `0.0155` | `FUNC_SAT_FAIL (ZZ=0, XX=1)` | 碼距跌至 `d=1`、LER 暴增 11 倍 |
| `Candidate_(2,3)_lrX` | `(2,3)` `tb=Z, lr=X` | **`2`** | `0.0254` | `FUNC_SAT_FAIL (ZZ=0, XX=1)` | 碼距跌至 `d=2`、LER 暴增 18 倍 |
| `Candidate_(3,2)_tbX` | `(3,2)` `tb=X, lr=Z` | `3` | `0.0011` | `FUNC_SAT_FAIL (ZZ=1, XX=0)` | 功能失敗（未產生 Bell 糾纏） |
| `Candidate_(3,2)_tbZ` | `(3,2)` `tb=Z, lr=X` | — | — | — | **DEM 編譯失敗**（非確定性 observable） |
| `Candidate_(3,1)_tbX` | `(3,1)` `tb=X, lr=Z` | `3` | `0.0008` | `FUNC_SAT_FAIL (ZZ=0, XX=0)` | 功能失敗（未產生 Bell 糾纏） |
| `Candidate_(1,3)_lrZ` | `(1,3)` `tb=X, lr=Z` | — | — | — | **DEM 編譯失敗**（非確定性 observable） |

> 結論：在 `4×4` 探索域並固定 `Q_0=(2,0)` 與 `2×2` Bell-Ancilla=`(1..2, 1..2)` 時，**不存在任何其他合法的 `D2` 候選位置**，僅 `(0,2)` 能同時滿足 `LS-SAT + Func-SAT + FT-SAT`。

---

## 三、 邊界／位置選錯會在哪一個編譯步驟失敗？

錯誤的邊界對齊或位置配置，在 `Stim + PyMatching` 編譯與解碼流程中會依違規本質落在三個不同階段失敗：

1. **Stim `detector_error_model()` 編譯階段直接報錯（無法進入 PyMatching）**
   - 觸發案例：`Candidate_(0,1)_tbZ`、`Candidate_(3,2)_tbZ`、`Candidate_(1,3)_lrZ`、`2x2+other_anc_(0,2)->(0,3)`。
   - 現象：Stim 直接拋出 `ValueError: The circuit contains non-deterministic observables.`（若 X/Z 穩定子排程或初始化與縫合規則衝突，則會在更早的 `R` 重置檢查就拋出 `non-deterministic detectors`），編譯階段即中止。
2. **DEM 可編譯，但 `shortest_graphlike_error()` 碼距跌破 `d`、PyMatching 邏輯錯誤率飆升**
   - 觸發案例：`Wrong_orient_(0,2)_tbZ`（`d=1`, `LER=0.0240`）、`Candidate_(2,3)_lrZ`（`d=1`, `LER=0.0155`）、`Candidate_(2,3)_lrX`（`d=2`, `LER=0.0254`）。
   - 現象：接縫處出現權重 $< d$ 的短路錯誤鏈，使 PyMatching 邏輯錯誤率較基準 `0.0014` 暴增 **11–18 倍**。
3. **單純 Z 記憶體保護看似正常（`d=3`），但 `TableauSimulator` 功能等價檢查（`Func-SAT`）失敗**
   - 觸發案例：`Candidate_(0,1)_tbX`、`Candidate_(3,2)_tbX`、`Candidate_(3,1)_tbX`、`2x2+other_anc_(1,3)->(0,3)`。
   - 現象：雖然沒有破壞該 qubit 本身的 Z 記憶體距離，但因跨接了錯誤的 Bell 邏輯算符組合（或未能接上對應的 $X/Z$ 邏輯邊界），輸入 $|+\rangle|0\rangle$ 後無法產生雙比特 Bell 糾纏（`ZZ=0` 或 `XX=0`），等價於沒有實作出 CNOT。

---

## 四、 關於 `2×2 + other_ancilla` 的額外補充說明（為何放棄 `221.html`）

針對「在 `2×2` Bell-Ancilla 外再加一塊 `1×1` `other_ancilla` 能否維持 1-Beat CNOT」之實測結果如下：

1. **`4×4` 網格內轉彎／側接的 `2×2 + other_ancilla` 不滿足條件**：
   - `2x2+other_anc_(0,2)->(0,3)`（試圖將 `M_ZZ` 紅邊界經 `(0,2)` 轉 90° 接到 `(0,3)`）：**DEM 編譯失敗**（`non-deterministic observables`），因單一 `1×1` 方塊無法在 1 beat 內同時轉換 $M_{ZZ}$ 與 $M_{XX}$ 邊界軸向。
   - `2x2+other_anc_(1,3)->(0,3)`（從右側藍邊界延伸）：**`Func-SAT` 失敗**（`ZZ=0, XX=1`）。
2. **唯有「沿同一邊界軸直線延伸」的 `2×2 + other_ancilla` 可通過 `Func-SAT`（但需 `5×4` 空間）**：
   - 實測將整組配置下移一列（`Q_0=(3,0)`、`2×2=(2..3, 1..2)`、`other_anc=(1,2)` 初始化 $|+\rangle$ 並隨右欄一起以 `MX` 測出、`D2=(0,2)`），Stim `TableauSimulator` 實測得到 `Z0=0, Z3=0, ZZ=-1, XX=1`，確實維持 1-Beat CNOT 功能。
   - 但此直線延伸構型已超出原本 `4×4` 區域（需 `5×4` 空間），且本質上只是將 `M_ZZ` 合併走廊拉長 `1d`，不具備額外的轉彎繞道彈性；因此放棄原 `221.html` 之 `4×4` 延伸設計，集中以 `22.html` 呈現標準 KOVAL-Q Fig. 13b 1-Beat CNOT。

---

## 五、 擴大版圖實測：`2×2 + other_ancilla` 任意 1–2 格延伸（嚴格 1 Beat = `d` cycles）

> 驗證腳本：`experiments/tactical_phase1_2026-12-16/verify_2x2_plus_other_anc_1beat.py`  
> 網格：`6×6` 邏輯格點（`18×18 = 324` data qubits，`d = 3`，`p = 0.001`，`5,000` shots）。  
> **時間定義確認**：所有合併穩定子（`Q0 + 2×2 Bell-Ancilla + 所有 other_anc + D2`）皆在**同一個 `d`-round 區塊（嚴格 1 Beat / 1 Tick）內同時量測完成**，`other_anc` 於該 Beat 開始時初始化（`RX`/`R`）並於該 Beat 結束時破壞性讀出（`MX`/`M`），**不是 2 Beat**。

| 測試構型 | `D2` 位置 | 延伸走廊 `other_anc` | DEM 狀態 | `graphlike_distance` | PyMatching LER | `Func-SAT` (Bell 糾纏) |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| **`1hop_straight_(2,2)->(1,2)_tbX`** | `(1,2)` | `D2:(2,2)`（直上 1 格） | `DEM_OK` | **`3`** | **`0.0008`** | **`BELL_OK (ZZ=1, XX=1)`** |
| **`2hop_straight_(2,2)(1,2)->(0,2)_tbX`** | `(0,2)` | `D2:(2,2),(1,2)`（直上 2 格） | `DEM_OK` | **`3`** | **`0.0014`** | **`BELL_OK (ZZ=-1, XX=-1)`** |
| **`both_straight_1hop_Q0(4,0)_D2(1,3)`** | `(1,3)` | `Q0:(4,1)` + `D2:(2,3)`（雙端各直延 1 格） | `DEM_OK` | **`3`** | **`0.0004`** | **`BELL_OK (ZZ=1, XX=1)`** |
| `1hop_left_(2,2)->(2,1)_lrZ` | `(2,1)` | `(2,2)`（左轉撞藍邊界） | `DEM_FAIL` | — | — | `FUNC_FAIL (ZZ=0, XX=-1)` |
| `1hop_left_(2,2)->(2,1)_lrX` | `(2,1)` | `(2,2)`（左轉撞藍邊界） | `DEM_FAIL` | — | — | `FUNC_FAIL (ZZ=0, XX=-1)` |
| `2hop_right_down_(2,2)(2,3)->(3,3)_tbX` | `(3,3)` | `(2,2),(2,3)`（右下撞藍邊界） | `DEM_FAIL` | — | — | `FUNC_FAIL (ZZ=0, XX=-1)` |
| `2hop_L_left_bent_(2,2)(2,1)->(2,0)_lrX` | `(2,0)` | `(2,2),(2,1)`（L 型轉左） | `DEM_OK` | **`2`** | `0.0154` | `FUNC_FAIL (ZZ=0, XX=1)` |
| `2hop_L_right_bent_(2,2)(2,3)->(2,4)_lrX` | `(2,4)` | `(2,2),(2,3)`（L 型轉右） | `DEM_OK` | **`2`** | `0.0118` | `FUNC_FAIL (ZZ=0, XX=-1)` |
| `2hop_L_right_up_bent_(2,2)(1,2)->(1,3)_lrX` | `(1,3)` | `(2,2),(1,2)`（直上再轉右） | `DEM_OK` | **`2`** | `0.0122` | `FUNC_FAIL (ZZ=0, XX=1)` |
| `2hop_L_left_up_bent_(2,2)(1,2)->(1,1)_lrX` | `(1,1)` | `(2,2),(1,2)`（直上再轉左） | `DEM_OK` | **`2`** | `0.0162` | `FUNC_FAIL (ZZ=0, XX=-1)` |

### 結論
1. **直線延伸（不轉彎）可在嚴格 1 Beat 內成立**：無論是單端延伸 1 格、2 格，或 `Q0` 與 `D2` 雙端同時各直線延伸 1 格，皆維持 `d = 3`、`LER = 0.0004–0.0014` 且 `BELL_OK`。
2. **任何 90° L 型轉彎或分岔延伸在目前標準 `1×1` 拼接下皆失敗**：
   - 轉向 `2×2` 藍邊界側直接 `DEM_FAIL`。
   - 強行將 `other_anc` 改為 L 型同色轉角走廊時，轉角處會使 `graphlike_distance` 跌落至 `d = 2`（LER 暴增至 `0.0118–0.0162`），且無法傳遞 `Z_2 Z_3` 邏輯算符（`ZZ = 0`，`FUNC_FAIL`）。

---

## 六、 為何 `22.html` 只有 `Q0` 需要 weight-3 穩定子，`Q3` 不用？（非嚴格鏡像對稱說明）

- **在邏輯層級上是 `X ↔ Z` 對偶對稱，但在實體穩定子網格層級上不是嚴格鏡像對稱。**
- 原因在於 Rotated Surface Code 的棋盤格奇偶定義 `(r + c) % 2`（偶數 = Z、奇數 = X）：
  - `Q0 = (2,0)` 的 270° 凹角位於 `(r=5, c=2)`，`5 + 2 = 7`（奇數 = **X**），且相鄰兩條外邊界（`Q0` 頂邊與 `Anc(1,1)` 左邊）剛好都是 **X (紅)**，因此該凹角**必須**補上一顆 weight-3 X 穩定子 `X(5,3)X(6,2)X(6,3)` 才能閉合 `M_XX`。
  - `Q3 = (0,2)` 的 270° 凹角位於 `(r=2, c=5)`，`2 + 5 = 7`（同樣是奇數 = **X**），但相鄰兩條外邊界（`Q3` 左邊與 `Anc(1,1)` 頂邊）卻是 **Z (藍)**！因為反射不翻轉 `(r + c) % 2`，該處不會產生 weight-3 Z 穩定子，而是由右側 `(2,8)` 的 weight-2 Z 穩定子閉合 `M_ZZ`。

---

## 七、 接入完整 CircLS（`seam=True`, `2d+2` 接縫欄 + Hook-Benign SE + 切角規則）之 L-Turn 實測

> 驗證腳本：`experiments/tactical_phase1_2026-12-16/run_circls_lturn_verified.py`  
> 直接呼叫 `1217/pdfs/CircLS-main/` 完整後端 `RoutedMultiPatchLSExperiment`（`d = 3`, `p = 0.001`, `5,000` shots）。

| 測試構型 | Qubit 數 | Observables | `graphlike_distance` | PyMatching LER | 狀態 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `1_Straight_M_ZZ_(0,0)->(2,0)` | 65 | 1 | **`3`** | **`0.0008`** | **`PASS_FULL_D3`** |
| `2_Yellow_L_turn_right_M_ZZ_(0,0)->(1,1)` | 65 | 1 | **`3`** | **`0.0008`** | **`PASS_FULL_D3`** |
| `3_Yellow_L_turn_left_M_ZZ_(1,0)->(0,1)` | 63 | 1 | **`3`** | **`0.0006`** | **`PASS_FULL_D3`** |
| `4_L_turn_with_2x2_obstacle_detour` | 200 | 2 | **`3`** | **`0.0014`** | **`PASS_FULL_D3`** |
| `5_T_junction_M_ZZZ_(0,0)_(1,1)_(2,0)` | 88 | 2 | **`3`** | **`0.0014`** | **`PASS_FULL_D3`** |

- **為何完整 CircLS 能把 `d=2` 撐回 `d=3`？**
  1. **`seam=True`（粗格距 `2d+2`）**：在相鄰 Patch 與走廊間保留 **1 欄／列 seam data qubits**，Data Patch 完整保留原貌，消除形狀錯位造成的接縫短路。
  2. **Section 5.2 切角規則 + `RotatedBentJointMeasurement` Hook-Benign SE 排程**：90° 外凸角切除與內凹角 weight-3 搭配無 hook 衝突的 CX 排程，讓直線、90° L-turn、避障繞道與 T-junction 全部達到完整 **`d = 3`**（`LER = 0.0006–0.0014`，較未修正前的 `0.0122–0.0170` 降低逾 10 倍）。
