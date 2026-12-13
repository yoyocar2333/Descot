# DASCOT ｜ 從一條路徑到完整電路的完成時間

**第 127 步，三個閘都想取用同一份 magic state。先送給誰，會讓最後一個 CNOT 早點完成？**

[① 原始碼實際差異](../../results/native_reward_cpu_2026-12-13/native.diff)　·　[② X/Z 與時間模型](../../ta_cost/model.py#L323-L371)　·　[③ 六次原始結果](../../results/native_reward_cpu_2026-12-13/summary.json)　·　[④ 離線互動重播](Simon.html)

| 完整 Simon_n6，同一個 9 × 9 配置 | Time step ↓ | Compile time ↓ |
|---|---:|---:|
| 原生 criticality，按剩餘相依鏈加權 | **138** | 28.972 ms |
| 原生 gates_routed，計算本步排入的閘數 | 142 | **28.189 ms** |

![同一時間軸上，q0 在兩組分別於 136 與 140 完成 T，最後的 CX 分別在 138 與 142 完成](timeline.png)

**讀圖**　淺色是運送，深色是閘。q3 雖然可以早 2 步完成，最後的 CX 卻需要 q0 和 q1。兩組的 q1 同時就緒，差別來自 q0。上圖只放最後一段，表格統計從初始化至六個輸出全部完成。

**量測範圍**　兩種評分都是原作者提供的選項。本組把原生搜尋接上助教的資源時鐘，讓每一步能回查到路徑、占用與相依性。這一個開發案例中，原生 criticality 領先 4 個模型步。編譯時間取各 3 次暖機後的 wall time 中位數，範圍分別為 28.299–35.511、27.808–30.178 ms。區間重疊，無法判定編譯加速。

## 01　我們在原碼改了哪裡？

原本的 SCMR slot 記錄同一輪可以排入哪些路徑。若一個動作要占用多步，下一輪搜尋就必須知道哪些 tile 還沒釋放。這也是為什麼只在排完後替每個閘加上常數，無法檢查下一條路是否合法。

[原作者 wisq 97c12a5](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py)　→　[本次實際套用的差異](../../results/native_reward_cpu_2026-12-13/native.diff)　→　[呼叫原生 driver 的位置](../../results/native_reward_cpu_2026-12-13/run.py#L121-L148)

| 原生函式 | 我們接入的功能 | 點開看實作 |
|---|---|---|
| `route_gate` | 排除未釋放 tile，依當下 X/Z 邊與可用製備位置選端點，沿用 Dijkstra | [端口與占用](../../ta_cost/model.py#L72-L110) · [端點組合](../../ta_cost/model.py#L209-L233) |
| `try_order` | 每次試排使用獨立狀態，保留原生順序搜尋 | [試排狀態](../../ta_cost/model.py#L206-L209) |
| `sim_anneal_route` | 先檢查可執行操作，再用原生 enumeration／SA 選擇。選定後才登記路徑與持續時間，推進時鐘 | [front → launch → after](../../ta_cost/model.py#L300-L388) |

這份 trace ＋ TA patch 在 **一個上游檔案新增 32 行，刪除 0 行**。另外由本組模組實作[完整 CCX 展開](../../results/ta_ccx_2026-12-13/lowering.py#L18-L67)、[事件時鐘](../../ta_cost/model.py)、[獨立合法性驗證](../../ta_cost/verify.py)和 [CPU 預算檢查](../../results/native_reward_cpu_2026-12-13/cpu_budget.py)。沿用原始 mapping、候選搜尋、兩種評分及平手規則。

## 02　如何從普通電路走到時間軸？

- [QASMBench 原始 Simon](../../benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm) 有 24 個操作。兩個 CCX 精確展開後，用 [56 筆操作](../../results/ta_ccx_2026-12-13/macro_map.json) 保留全部 T／T†、barrier 和六個量測。q5 即使只等待也占一個資料位置。
- [原生 unit-time 對照](../../results/ta_ccx_2026-12-13/README_ZH.md) 的路由投影是 22 個 SCMR slots。關閉擴充後核對原路徑、執行次數與 RNG。早期[僅加 trace 的 84 組測試](../../results/native_trace_2026-11-30/README_ZH.md)另列。
- [助教成本表](../../ta_cost/profile.json) 的 H 花 0 步並交換 X/Z 邊，Rotate 需空鄰格連占 3 步，CNOT 從控制端 Z 接到目標端 X，至少一個空中繼格且占 2 步。冷啟動製備 10 步，每個相鄰 Move 1 步，T／T† 另需 1 步，Commit 推進共同時鐘。此例移動的是 magic state，沒有資料區塊旋轉。
- Simon 的 T 校正採理想即時追蹤。這裡的 138／142 是助教模型時間，與實體 QEC rounds、Stim TICK 或 ns 均無已驗證的固定換算。要看實際編碼電路可開下方另一個來源。

## 03　第 127 步的三個選項

| 原生試排順序 | 路徑格數 | criticality | gates_routed |
|---|---:|---:|---:|
| q3 的 T | 3 | 1 | **1，先遇到** |
| q0 的 T | 9 | **2，先達最高分** | 1 |
| q1 的 T† | 7 | 2 | 1 |

三條路都要從位置 53 取貨。當步閘數全為 1，原生平手規則保留第一個 q3。相依鏈權重則先選 q0。**短路徑恰好排第一，程式沒有拿路長打分。**

| q0 的工作 | criticality | gates_routed |
|---|---:|---:|
| 製備位置與出發時間 | 53，t = 127 | 71，t = 129 |
| 相鄰運送 | 8 步 | 10 步 |
| T 完成 | 127 + 8 + 1 = 136 | 129 + 10 + 1 = 140 |
| 最後 CX 完成 | max(136, 136) + 2 = **138** | max(140, 136) + 2 = **142** |

[候選與實際路徑](../../results/native_reward_cpu_2026-12-13/reader_v2/mechanism.json) · [左側事件](../../results/native_reward_cpu_2026-12-13/criticality/repeat_0/timeline.json) · [右側事件](../../results/native_reward_cpu_2026-12-13/gates_routed/repeat_0/timeline.json)

[事前協議](../../results/native_reward_cpu_2026-12-13/protocol.json) 固定六個資料區塊、16 個冷啟動位置、seed 1、每次編譯最多接受 1 CPU 秒。六次都未觸限。計時含來源讀取、展開、搜尋、時鐘與記錄，不含既有 mapping、獨立驗證與輸出寫檔。前 22 個共同狀態的候選一致，分岔後可用資源跟著改變。這是兩套完整策略的結果，無法單獨歸因於一次選擇。

## 04　另外兩個能回答的問題

**換成我們自己的策略，贏了嗎？**　[完整 3_17_13 對照](../updates/2026-12-12-native-ready-group.md) 中，本組讓當前一群操作從第 52 步提前到 48 步完成，後續關鍵 CX 和製備反而延後，完整時間由原生 120 增至 124 步，舊下界策略為 122。據此停止該策略，保留原生基準。

**有沒有真正接到編碼電路的成果？**　另一份[完整 MQT graph-state](../NATIVE_GRAPHSTATE_2026-12-07_ZH.md) 經 TQEC 編譯，原生候選順序改變後，[ancilla 路徑格數總和](../../figures/native_graphstate_geometry_2026-12-07.svg) 從 60 降到 44，減少 **26.7%**。三組[編碼時間軸](../../figures/native_graphstate_timeline_2026-12-07.svg) 同為 699 Stim TICK。這項改善在路徑用量，與 Simon 的模型時間分開比較。

## 現場重播

可直接下載[完整離線包](DASCOT-1214.zip)，解壓後依 START.txt 操作，內含互動檔、三分鐘講稿、驗證器和六份原始時間軸。

若只要互動版，在 GitHub 開啟 [Simon.html](Simon.html)，按 **Download raw file** 後用瀏覽器開啟。點「127 選路」→「129 運送」→「136 匯合」→「終點」，可用方向鍵逐步檢查。下方可展開原碼、原始 QASM 與完整 56 筆紀錄。現場沒有網路也能使用已下載的檔案。

在研究分支根目錄執行以下指令只需 Python 3.12 標準函式庫。它讀回六份凍結結果，逐份驗證完整來源、資源、事件、時限與檔案雜湊，重算中位數並比對互動頁。

```bash
python3.12 docs/demo-1214/replay.py
```

[重播程式](replay.py) · [原實驗完整驗證記錄](../../results/native_reward_cpu_2026-12-13/reader_v2/verify.txt) · [完整環境與實驗步驟](../../results/native_reward_cpu_2026-12-13/README_ZH.md) · [文獻與方法對照](../RELATED_WORK_2026-11-16_GATE_ZH.md) · [研究快照 5183c45](https://github.com/yoyocar2333/Descot/commit/5183c451225396f1529311df7036438512839340)

本頁重播既有結果，0 次新編譯，0 new shots，μ = 0。
