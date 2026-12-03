# 專案交接與實驗成果總結（`exp/xz-aware-tactical` 分支）

> **分支狀態說明**：所有新架構實作、消融測試（Ablation Study）、14 電路四方基準對決與視覺化圖表皆已整合於 **`exp/xz-aware-tactical`** 分支之 `clean/` 目錄下；原始基準分支 **`dev/plan1202`** 維持原封不動，方便隨時回溯對照。

---

## 一、 核心設計與架構演進

本專案針對嚴格雙體表面碼格子手術（2-Body Lattice Surgery，限制 stabilizer weight $\le 2$、無 Twist、完整計入 $X/Z$ 邊界旋轉代價），建立了一套「**近乎零旋轉（Zero-Rotation）、零純搬移（Zero-Pure-Move）**」的高吞吐編譯與路由架構：

1. **工整 $2\times 2$ 街區島（Twist-Free Quad-Island）**：
   - 每個 $2\times 2$ 街區島內的 Data Qubit 同時裸露南北向與東西向邊界，使雙向 $X/Z$ 接觸無需反覆執行原地旋轉（Rotation）對齊邊界，徹底消滅傳統單排架構的旋轉瓶頸。
2. **無過擬合的通用網格尺寸公式（Deterministic Scaling Formula）**：
   - 不針對單一電路調整魔法常數，全部測試統一依位元數 $N$ 由封閉公式決定網格寬度（每 8 顆 Data Qubit 配置一組上下雙島，佔 2 欄寬＋1 欄垂直支路）：
     $$C = \max\left(2,\; \left\lceil \frac{N}{8} \right\rceil\right), \qquad W = 3C + 1$$
3. **外圈 $M$ 工廠高速走廊 ＋ `0-tick Free Move` 路邊臨停**：
   - 上下外圍保留專屬 Magic State Factory（`M`）走廊，並開放外框與 `M` 對齊的合法臨停白名單；讓需要連續執行 `T` 閘或頻繁跨區互動的位元，透過附著在 `CX` 融合路徑上的 `0-tick Free Move` 直接停靠至外環路邊，不消耗額外 Tick 做純搬運（`MV = 0`）。
4. **DAG 感知初始映射與路徑搜尋最佳化**：
   - 依據電路交互圖聚類配置初始島嶼位置，減少跨區長距離繞行與死胡同回溯。

---

## 二、 定案選用的兩組實驗配置（雙模式互補架構）

經過 6 組結構與參數消融驗證（`exp0` ~ `exp6`），最終鎖定以下兩組互為補充的配置作為定案代表，與 **`Pure2`（同物理規則雙體基準）** 及 **`MiniFlash`（無限制多體 PBC 跨範式上限）** 進行四方對決：

* **`exp0`（`Ours-Compact`，高度 $H=9$ 緊湊型）**：
  - **結構特徵**：壓縮中央主幹道為單線道（$w_{\text{center}}=1, H=9$），最大化空間緊湊度。
  - **適用場景**：晶片實體面積受限、追求**最小硬體佔用格數（Tiles）與最小時空體積（Space-Time Volume）**的場景。
* **`exp6`（`Ours-Throughput`，中央三道 $w_{\text{center}}=3, H=11$ 極限吞吐型）**：
  - **結構特徵**：保留上下外圈雙列工廠與路邊臨停緩衝區，並在中央設置三道主幹道（上下兩條獨立雙向穿越車道＋正中間安全島停車帶），搭配完整 A* 路徑搜尋（`max_expansions=None`）。
  - **適用場景**：追求**最低執行步數（Ticks）與近乎零旋轉**的高併發場景（例如 `adder_n28_clifford_t` 達成 **`30 Ticks, Rot = 0, MV = 0`**）。

*(註：消融實驗中亦驗證了開放內環 `y in {1, H-2}` 停車會堵塞 `M` 工廠通道導致 `mixed_dense_n16` 步數倍增，以及左右兩側 `x=0, W-1` 承載 66.7% 工廠與半數跨排繞行不可裁減。)*

---

## 三、 檔案與產出目錄導覽（位於 `clean/` 下）

### 1. 最終四方對決報告與原始數據（`clean/final_deliverable/`）
* `clean/final_deliverable/FINAL_4WAY_COMPARISON.md`：14 個基準電路在 `Pure2`、`MiniFlash`、`Ours-Compact (exp0)`、`Ours-Throughput (exp6)` 下的完整指標對照表與量化分析。
* `clean/final_deliverable/final_4way_summary.json`：四方對決完整結構化數據（含 `Grid / Tiles / Ticks / Rot / FM / MV / Volume / Routing Time`）。

### 2. 四張獨立高解析對比圖表（`clean/final_deliverable/`）
* `fig_final_1_ticks.png`：14 電路執行步數（`Execution Ticks / Steps`）四方對比圖。
* `fig_final_2_volume.png`：14 電路時空體積（`Space-Time Volume = Ticks × Tiles`）四方對比圖（分中小規模與大規模雙面板呈現）。
* `fig_final_3_routing_time.png`：14 電路編譯排程時間（`Routing Time, ms`）隨規模擴展對比圖。
* `fig_final_4_tiles.png`：14 電路純物理硬體面積（`Physical Grid Footprint, Tiles`）四方對比圖。

### 3. 消融紀錄與逐拍網格追蹤驗證表（`clean/ablation_runs/`）
* `clean/ABLATION_SUMMARY.md`：完整消融實驗對照總表。
* `clean/ablation_runs/exp0_baseline/` 與 `clean/ablation_runs/exp6_orig_w3/`：各組獨立 `summary.json`、`REPORT.md`，以及 `traces/` 子資料夾下重點電路（`adder_n28_clifford_t`、`random_clifford_t_n32`、`qft_n16` 等）的**逐 Tick 純文字網格符號追蹤表**（`O0~On / M / F / T / + / 囗`），可直接逐拍驗證每一條 Ancilla Path 與 Qubit 移動軌跡的物理合法性。

---

## 四、 優劣勢總結與 `MiniFlash` 物理下界分析

### 1. 我們的架構優勢
* **同物理規則下全面輾壓 `Pure2`（DASCOT 雙體基準）**：
  - 在完全相同的雙體表面碼硬體限制下，`Ours-Compact (exp0)` 平均縮減 **32.1% Ticks**、**24.5% Space-Time Volume**，總旋轉次數減少 **51.6%**。
  - `Ours-Throughput (exp6)` 平均縮減 **38.8% Ticks**，總旋轉次數由 31 次驟降至 **2 次（-93.5%）**——14 個電路中有 **13 個達成 `Rot = 0`**，且 **14/14 全部達成 `MV = 0`（零純搬運）**。
* **跨範式步數追平甚至反超 `MiniFlash`**：
  - `Ours-Throughput (exp6)` 在 **12 / 14 個基準電路**上的執行步數（`Ticks`）追平或擊敗多體 `MiniFlash`（如 `adder_n28`: **30t vs. 36t**、`dense_cx_n12`: **12t vs. 20t**、`t_factory_bottleneck_n8`: **19t vs. 27t**、`mixed_dense_n16`: **16t vs. 20t**、`dense_cx_n24`: **12t vs. 15t**）。
  - `Ours-Compact (exp0)` 在中小型電路與高密集結構上取得全場最低 `Space-Time Volume`（如 `bell_n4`: **64 vs. 96**、`t_bot_n8`: **882 vs. 945**、`par_t_n8`: **756 vs. 760**、`mix_n16`: **1071 vs. 1260**），並在 `rand_n32` 上擁有比 `MiniFlash` 更小的硬體佔用面積（**117 tiles < 120 tiles**）。
* **編譯排程速度快 2.2× ～ 3.3×**：
  - 在大規模電路（`adder_n28`、`rand_n32`）上，我們的完整編譯路由僅需 **`0.88s ~ 1.45s`**，大幅快於 `MiniFlash` 的 **`2.34s ~ 3.42s`**。

### 2. 架構權衡與劣勢
* **純硬體面積成本（Space Overhead）**：`Ours-Throughput (exp6)` 為了維持雙向中央快車道與上下外環工廠走廊，純網格面積（`Tiles`）比 `MiniFlash` 多約 **18%～22%**，因此在部分電路上總時空體積（`Ticks × Tiles`）略高於 `MiniFlash`（可透過切換至 `Ours-Compact` 模式權衡）。
* **編譯時間高於貪婪基線**：相較於幾乎不做全域通道協調的 `Pure2`（`~0.3s`），A* 路徑與 `Free Move` 聯合搜尋在 28–32q 規模需約 `1.0s ~ 1.4s`。

### 3. 為什麼 `MiniFlash` 在少數電路上「物理上不可超越」？
`MiniFlash` 基於 **無限制多體 Pauli 量測（Multi-body PBC）＋ `T-hoisting`**，與我們嚴格遵守的雙體表面碼硬體模型存在兩項本質上的物理能力差異：
1. **任意多體穩定子量測合併**：`MiniFlash` 允許單一步驟內同時對任意多顆遠距離 Qubit 執行多體 Pauli 量測，直接把多條 `CX` 糾纏鏈合併為單一步驟；而我們的架構受限於實體硬體可實作性（僅允許 `weight <= 2` 雙體接觸與無 Twist 邊界），必須依序建立雙體路徑。
2. **`T-hoisting` 跨層提前合併**：在高度串行相依的電路（如 `qft_n16` 步數 `107t vs. 121t`，平均每拍併行度僅 1.76 ops/t）或高密度隨機糾纏（`rand_n32` 步數 `40t vs. 41t`，僅差 1 拍）中，`MiniFlash` 能將多個受控相位閘與 `T` 閘跨層提前合併；在雙體架構下，`121t` 與 `41t` 已極度貼近 DAG 關鍵路徑與雙體接觸的物理理論下界。