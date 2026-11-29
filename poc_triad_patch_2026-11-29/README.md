# Collision-Gated Dynamic Routing POC (`poc_triad_patch_2026-11-29`)

本資料夾整理第 23 頁 Appendix「**Future Work: Collision-Gated Dynamic Routing**」的完整可重現程式碼、C++ 尋路核心與實測結果。

## 目錄結構

```text
poc_triad_patch_2026-11-29/
├── README.md
├── poc_triad_path_oracle.cpp
├── poc_triad_router.py
├── run_poc_triad_benchmark.py
├── plot_poc_witness.py
└── results/
    └── poc_triad_2026-11-28/
        ├── benchmark_summary.json
        ├── benchmark_summary.md
        └── seed_41001_comparison.png
```

---

## 1. 一鍵編譯與重現指令

> **執行位置說明**：`poc_triad_router.py` 與 `run_poc_triad_benchmark.py` 需讀取主專案根目錄的 `lookahead.py` 與 `benchmarks/` 下的公開 `.qasm` 電路。請將本資料夾內的檔案覆蓋至專案根目錄（或於專案根目錄執行）後，依序執行下列指令。

### 環境依賴
- **C++ 編譯器**：支援 C++17 的 `g++`（或 `clang++`）
- **Python 套件**：`numpy`, `matplotlib`（Python 3.11+；`poc_triad_router.py` 已內建輕量純 Python OpenQASM 2.0 DAG 解析備援，無 `qiskit` / `stim` 時亦可直接重現）

### 一鍵編譯、基準重跑與繪圖驗證（Windows PowerShell）

```powershell
# 1. 編譯 A* 最小轉折尋路核心（零警告、O3 最佳化）
g++ -std=c++17 -O3 -Wall -Wextra poc_triad_path_oracle.cpp -o results/poc_triad_2026-11-28/poc_triad_path_oracle.exe

# 2. 重跑 Seed 41001–41005 與 6 個公開電路基準測試
python run_poc_triad_benchmark.py

# 3. 驗證 Seed 41001 雜湊並重新繪製左右網格對比圖
python plot_poc_witness.py
```

### 預期驗證輸出
- **6 個公開電路**（`cat_state_n4`, `hs4_n4`, `bell_n6`, `bell_n4`, `grover_n2`, `linear_seed01`）：`dynamic_route_calls = 0`，`gated` 與 `fixed` 步數完全一致，排程中位數耗時 **`0.17–0.65 ms`**。
- **Seed 41001 碰撞見證**（`synthetic_collision_seed_41001`）：
  - `Fixed Two-Step`：`2` Steps、Protected idle = `18` block-z、中位數耗時 **`0.39 ms`**。
  - `Gated Triad POC`：`1` Step、Protected idle = `3` block-z、總中位數耗時 **`2.49 ms`**（其中 C++ A\* 核心僅 **`0.17 ms`**）。
  - 路徑轉折數：`op 5: CX_{0,2}` 維持最短 L 型直達 `(0,0) -> (0,6) -> (6,6)`（**`1` turn**）；`op 6: CX_{1,3}` 針對衝突點 `(3,6)` 局部避讓 `(3,3) -> (3,5) -> (8,5) -> (8,9) -> (9,9)`（**`3` turns**）。

---

## 2. 核心機制說明（Collision-Gated Guardrail）

為了避免動態尋路在無衝突電路上引入不必要的編譯與 IPC 開銷，`poc_triad_router.py` 中的 `gated_trigger_decision()` 實作了雙重門控機制：

1. **Fast-Path 零開銷守門**：在每個 ready front 先計算所有 CNOT 的固定 L 型足跡（`fixed_cnot_footprint`）。若所有固定足跡兩兩點不相交（`not collisions`），或剩餘 CNOT 已經達到依賴深度下界且無碰撞（`dependency_lb_reached`），排程器直接走 fast-path，**`0` 次呼叫 C++ 尋路核心**（6 個公開電路實測全數為 `0` calls，`0.17–0.65 ms`）。
2. **衝突觸發局部繞道**：僅當偵測到固定路徑發生頂點碰撞（例如 Seed 41001 中 `CX_{0,2}` 與 `CX_{1,3}` 共享頂點 `(3,6)`）時，才觸發 A\* 動態繞道；並依優先順序保留高優先順序閘門（`op 5`）的最短 1-turn L 型路徑，僅讓低優先順序閘門（`op 6`）做最小轉折的點不相交局部避讓。

---

## 3. 原創設計 vs. 文獻來源釐清（Provenance）

### 自研實作部分
- **碰撞門控觸發器（Collision-Gated Guardrail）**：在 `poc_triad_router.py` 中結合固定足跡碰撞檢查與依賴深度下界判定，確保無衝突時零 kernel 呼叫。
- **與 `wisq` 解耦的 Python Adapter**：獨立於 `wisq` 的排程與幾何檢驗層（`explicit_geometric_adapter`），含四連通性、無自交、活體 patch 避讓、checkerboard parity 檢查與 `-total_xy_turns` 優先順序裁決。
- **整數複合代價一致 A\* 尋路核心**：於 `poc_triad_path_oracle.cpp` 設計 `g = (steps << 12) | turns` 與一致曼哈頓下界啟發式 `h = (|x - tx| + |y - ty| + (1 - z)) << 12`，保證全域最短步數且 L-turn 次數最少。
- **世代標記（Generation Stamping）零配置工作區**：以可重用 `SearchWorkspace` 搭配 `cur_blocked_stamp` / `cur_state_stamp` 消除每次查詢的動態記憶體配置與全陣列清零，將 C++ 核心中位數延遲壓低至 `0.17 ms`。

### 文獻概念借鑒與邊界聲明
- **文獻來源**：借鑒 **Hamada et al. (*Quantum* 2026)** 關於「點不相交動態繞道（vertex-disjoint detour routing）」的幾何繞道概念。
- **目前 POC 邊界**：本實作僅在**抽象 2D XY 投影網格**上驗證概念可行性（POC），**尚未**包含完整 3D 時空展開（3D spacetime expansion）與 `CircLS` 實體轉角／物理步數校準；實體轉角成本量化列為後續研究工作（Next Step）。
