# 結果總覽

[回首頁](../README.md) · [原碼差異／執行方式](README.md)

**先選一列，再進該批 README；不需要遍歷全部資料夾。** 以下數字是既有凍結結果，不是本次整理新增的實驗。SCMR slots、template block-z、Stim TICK、emitted moments 和編譯 wall seconds 各有定義，不能互換。

## 目前主線：原生 DASCOT 到編碼事件時間軸

| 要看什麼 | 已有成果／判定 | 詳細入口 |
|---|---|---|
| 最新完整公開來源：MQT graph-state | 保留 13 原操作／4 輸出；18 次 ideal compile、兩份互異完整幾何；ancilla 路徑面數總和 60→44。三控制同為 699 TICK／700 moments，達固定 profile 下界；保留資源取捨，停止此例縮時調參 | [方法與圖](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [raw／重播](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_graphstate_2026-12-07/README_ZH.md) |
| 完整原始隨機輸出：LPN | 保留 16 原操作／5 輸出與全部 lifetime；7 個完整 boundary cases 覆蓋 10 個 source generators；原輸出分布精確核對。426 TICK；兩個 CX 共 target，採納支援，不當競爭排程收益 | [方法](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_LPN_READOUT_2026-12-06_ZH.md) · [raw／重播](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_lpn_2026-12-06/README_ZH.md) |
| 受限移動／X-Z 狀態操作：hs4 | 原 636 TICK 無移動基準保留；gallery move-rotation 的 compact 版本 678、padded 699 TICK。完成狀態／後續 source gates／操作成本資格；這些動作未優於原基準 | [操作與成本](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_REORIENTATION_2026-12-05_ZH.md) · [compact raw／重播](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_reorientation_compact_2026-12-05/README_ZH.md) |
| 原作者基準可重現 | 原碼／trace 關閉／trace 開啟各 84 份完整 schedule hashes 一致；搜尋 counts／最終 RNG 亦核對 | [trace 契約](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) · [raw／重播](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_trace_2026-11-30/README_ZH.md) |

完整 gate／output 支援範圍見 [active native 支援分母](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-07.json)；它不取代歷史其他 adapter 或 42-source intake 的分母。T／feedback 等未完成完整 physical 支援的來源保留拒絕原因。

## 原 SCMR 搜尋成果：保留成功，也分清方法

| 方法／範圍 | 既有結果 | 如何使用 |
|---|---|---|
| Two-step bounded 搜尋：原 Phase 1 | 固定 24 組 synthetic held-out 配對，相對 one-step 中位 routed depth −3.69%；16 勝／8 平／0 負 | [Phase 1 證據](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/phase1/PROGRESS_ZH.md)；是原 SCMR 抽象、每決策工作預算的結果，不是同 CPU 或完整 FT 時間收益 |
| 完整公開來源順序搜尋 | `3_17_13` Compact 的 Two48 相對 Author：6 勝／4 平／0 負，平均 25.6→25 slots；與 One48 全平。來源、其他持平設定、搜尋與時間帳全保留 | [完整來源與方法比較](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/original_objective_2026-11-30/README_ZH.md) · [完整 summary](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/original_objective_2026-11-30/summary.json) |
| Author＋Two：直接在原生搜尋加 next-front reward | synthetic 12 勝／6 平／6 負，中位深度 −0.55%、時間 1.115×；public 0／60／0、時間 1.063× | [reward-only 對照](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/author_native_two_2026-11-28/README_ZH.md)；保留為 development control，不預設啟用 |

One48／Two48 與 Author＋Two 的候選搜尋改動不同；[程式差異表](README.md)逐項對照。表中各批資料的 development／held-out 標籤保留當時原定義；已曝光來源對新假說一律當 development。

## 同學內容與歷史次要線

<details>
<summary>同學分支審查、封存 physical／DEM、早期結果（展開）</summary>

| 分區 | 入口 | 使用方式 |
|---|---|---|
| 同學 plan1202 | [審查與採納判定](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_PLAN1202_REVIEW_2026-12-02_ZH.md) | 模型重播、完整來源與 protocol 邊界分開 |
| 同學 XZ tactical／五份補件 | [XZ 審查](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md) · [補件核對](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md) | 保留可用 state／trace 介面與全部未吻合紀錄，不整支 merge |
| Readout／DEM 等次要研究 | [11/16 歷史計畫與證據連結](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md) | 保留校準／完整 composition／held-out 門檻；例行工作不續跑 noisy pilot |
| Bell／hs4 完整 physical pilots | [Bell 日期紀錄](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/updates/2026-11-04.md) · [hs4 日期紀錄](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/updates/2026-11-02-public-hs4.md) | 歷史 noise／decoder／observable scope 各自獨立，不能當成新主線 FT makespan 收益 |
| 更早的研究紀錄 | [日期更新全集](https://github.com/yoyocar2333/Descot/tree/917ff3d0662304f9e85c3a0036780456f909344d/docs/updates) · [原 Phase 1 重現說明](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/phase1/REPRODUCTION.md) | 依日期找原始設計、來源、raw 與停止結果 |
| 已交報告 | [presentations/](https://github.com/yoyocar2333/Descot/tree/917ff3d0662304f9e85c3a0036780456f909344d/presentations) | 保留已交版本，不自動製作新簡報 |

</details>

## 一批結果只需先看哪些檔案

| 問題 | 先看 |
|---|---|
| 結論、勝平負與範圍？ | 該批 `README_ZH.md`、`summary.json` |
| 取樣／編譯前固定了什麼？ | `protocol.json`、`freeze.json`，以及該批 candidate／admission freeze |
| source／plan／ideal 是否可追溯？ | 該批 hash ledger／artifact hashes；名稱依該批 README |
| 原始 paths、事件、電路在哪？ | [legacy archives manifest](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/archives/manifest.json)；graph-state 另用 [七段 manifest](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_graphstate_2026-12-07/archive_parts.json) |
| 執行量與計時？ | 該批 journal／timing／execution accounting，不把 reuse 當新執行 |
| 失敗或停止的批次？ | 相鄰 `stopped`／`preflight_failure`／attempt capsule 與該批說明；不得刪除補成成功 |

還原與重播使用[統一執行說明](README.md#執行方式)，再進各批的詳細命令。完整研究分支的凍結檔案保留原路徑與 bytes；本封面分支用固定快照連結索引它們。
