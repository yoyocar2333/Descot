# DASCOT 研究與原生擴充

**課程實驗已結案。** [最後的完整電路驗證](results/hs4_closeout_2027-01-02/README_ZH.md)顯示，固定 Compact 資源和資料位置時，hs4_n4 最少需要 6 個助教模型步，原生退火已達到這個下限。保留原生預設。

**[12/14 現場展示｜原碼改動、完整 Simon 排程與互動重播](docs/demo-1214/README.md)**

以原作者 DASCOT 為基底，研究在固定 layout／資源與編譯預算下，納入 X／Z 邊界狀態及有 backend 依據的操作時間，能否改善完整電路的容錯執行 makespan。

**平常只需要三個入口：**

| 想做什麼 | 從這裡開始 |
|---|---|
| 看懂原作者做了什麼、我們改了哪裡、找實作 | [程式導覽與原碼差異](docs/README.md) |
| 找目前成果、原始數據、圖、還原與重播指令 | [結果總覽](results/README.md) |
| 查閱研究沿革 | [報告後研究方向](docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md) |

## 目前做到哪裡

- **[T 閘時間與隨機供應審查](reviews/peer_supply_2026-12-15/README_ZH.md)**。改用同步聯合量測做敏感度測試，3_17_13 固定供應下按需 → 提早為 96 → 84 模型步。下方兩批採用逐格運送，請分開比較。

- **[原作者 3_17_13 縮短 4.17%，看三路並行與通道阻塞](results/native_mixed_supply_2026-12-15/README_ZH.md)**。原生搜尋配合逐閘製備，助教模型 120 → 115 步，編譯中位數 38.212 → 37.689 ms。完整 qec_en 對照維持 33 步。

- **[完整 Simon 縮短 16 步，點開看時間圖與原碼](results/native_supply_overlap_2026-12-14/README_ZH.md)**。同版圖、同原生路徑，讓工廠在 CNOT 啟動時製備。助教模型 138 → 122 步（−11.6%），編譯時間中位數 31.441 → 29.652 ms。限一個開發來源。

- **原生reward與CPU上限對照**：同一完整Simon、每compile相同1CPU秒接受上限，原criticality138步／gate-count142步，三次wall median0.028972／0.028189s；完整來源／pool／事件圖重播通過。保留原criticality的4步優勢，沒有改稱新方法或physical收益。[原碼差異、完整證據與最新reader](results/native_reward_cpu_2026-12-13/README_ZH.md)

- **完整CCX來源已接通**：Simon保留24原操作／6輸出，標準分解為56事件後沿用原生DASCOT與助教模型，實測138 TA steps／compile0.025684s；64×64完整邏輯與事件／資源重播通過。兩處有真實不同gate候選，尚未比較縮時；physical T門檻保留。[原碼差異、raw與重播](results/ta_ccx_2026-12-13/README_ZH.md)

- **完整終端回授已接通**：`qec_sm_n5`全部14事件／3個條件式X／5輸出，以完整32個POVM effects驗證controller等價，原生量子component為272 TICK，declared-basis d3；完整hybrid時間待classical latency。[實測、原碼差異與重播](results/native_terminal_feedback_2026-12-13/README_ZH.md)

- **完整原碼供應前推與比較**：`3_17_13`全部36操作／16wires，已把當前資源clone與原生後續路由接入事前評分。相同shadow預算三控制為120／122／124 TA steps；局部群完成52→48，卻延後critical CX與供應，停止此局部目標。完整原碼／state隔離／事件圖驗證保留。[集中結果與原碼差異](results/native_ready_group_2026-12-12/README_ZH.md)
- **完整 S† 公開來源**：沿用原生搜尋與助教成本表，完整 `error_correctiond3_n5` 的119操作／5輸出，Compact／SquareSparse皆96 time steps；精確邏輯與完整輸出重播通過，已達模型下界，停止此例調參。[結果與只讀重播](results/ta_complete_2026-12-09/README_ZH.md)
- **助教指定成本模式**：已直接接入原生 DASCOT，完整 `qec_en_n5` 為 **33 time steps／compile 0.008977 s**；保留全部 30 操作／5 輸出，含 magic-state 準備與運送。這是指定 tile 模型；[成本、原碼差異與重播](results/ta_cost_2026-12-09/README_ZH.md)集中在同一入口。
- **原方法可重現**：固定 wisq revision；原碼、trace 關閉、trace 開啟，各 84 份完整排程的 hashes 一致。[原生基準證據](results/native_trace_2026-11-30/README_ZH.md)
- **已接上編碼時間軸**：完整 hs4、LPN、MQT graph-state 的受限支援域保留原 gates／讀出，連到原生 paths、完整 data lifetime 與實際編碼事件。[目前結果與支援範圍](results/README.md)
- **編譯前時間門檻**：原生輸出的 clock estimator 對上 39 份既有 emitted timelines；新固定 6q graph-state 的兩份合法候選均達 profile 下界，依事前規則停止縮時調參。[工具、證據與範圍](results/native_time_2026-12-08/README_ZH.md)
- **最新資源取捨**：graph-state 的 native-order 控制使 ancilla 路徑面數總和 60→44；三個控制皆為 700 emitted moments／699 Stim TICK，達到當前固定 profile 的時間下界。[完整證據](docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md)
- **接下來**：停止在此來源增生局部代理目標、seed或權重；回到完整physical gate／protocol支持、必要原法同CPU與完整公開來源門檻。μ 維持 0。

既有 SCMR 搜尋收益、Author＋Two 直接對照、同學分支審查與次要 physical／DEM 研究，均在[結果總覽](results/README.md)分區保留。同學最新 [T 雙分支審查](reviews/peer_t_2026-12-09/README_ZH.md)：兩份62／90 TICK幾何與局部距離3精確重現，可採納；magic-state／T作用／條件式S尚待補，不提升完整T支援。

## 原始碼在哪裡

原始 DASCOT 在 [qqq-wisc/wisq](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)，固定 revision `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`；`Descot` 是本組研究 repository 的名稱。

| 位置 | 用途 |
|---|---|
| `../external/wisq` | setup 使用的 pinned upstream；新 patch 在另外的隔離 working copy 套用 |
| [patches/](patches/) | 原 trace／port-state patch，以及可選 TA 成本 patch；[套用方式與差異](results/ta_cost_2026-12-09/README_ZH.md) |
| 根目錄 `native_*.py`、`run_native_*.py` | 我們的原生 state／lowering／驗證與執行入口；[按功能找檔案](docs/README.md#按功能找檔案) |
| [benchmarks/](benchmarks/) | 固定來源、license、完整來源支援與家族分組 |
| [results/](results/README.md)、[archives/](archives/) | 結果索引與不可改寫的原始快照 |
| [reviews/](reviews/)、[presentations/](presentations/) | 同學內容審查與已交簡報，保留原狀 |

本次整理閱讀入口，保留凍結程式與 raw 的原路徑，讓既有 import、hash 與重播仍有效。歷史日期紀錄由[文件導覽](docs/README.md#歷史文件與參考資料)進入，首頁不再逐日堆疊。

環境與重播請看[執行方式](docs/README.md#執行方式)；單純閱讀結果不需要安裝依賴或重跑實驗。
