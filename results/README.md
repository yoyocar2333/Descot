# 結果總覽

[回首頁](../README.md) · [原碼差異／執行方式](../docs/README.md)

**先選一列，再進該批 README；不需要遍歷全部資料夾。** 各列數字指所連結批次的凍結結果。TA time steps、SCMR slots、template block-z、Stim TICK、emitted moments 和編譯 wall seconds 各有定義，不能互換。

## 目前主線：原生 DASCOT 到編碼事件時間軸

| 要看什麼 | 已有成果／判定 | 詳細入口 |
|---|---|---|
| 課程結案，hs4_n4 能否從 6 步縮到 4 步？ | 固定 Compact 板形與靜態位置，16 種擺放最少 6 步，8 種最少 8 步。原生路由逐一達到最短時間 | [完整窮舉與驗證](hs4_closeout_2027-01-02/README_ZH.md) |
| 如何保留 X/Z 排程並降低編譯時間？ | 原生 18 組起點，提前停止比完整試走少用 31.19% CPU，再略過重疊分數較差者合計省 52.25%。步數全平，原生退火仍最快 | [編譯時間與等價核對](placement_stop_2027-01-02/README_ZH.md) |
| 改用九份完整電路，擺放試走仍值得嗎？ | 原生起點 1 勝、17 平、0 負。Compact 8q-cx25 從 9 步降至 8 步。18 組編譯 wall 中位數 9.08 → 27.60 ms，保留原生預設 | [逐電路成本與路徑](placement_transfer_2027-01-01/README_ZH.md) |
| 原生擺放評分相同時，先試走有用嗎？ | 允許 S† 讓路時，Compact 40 組 98 → 96，其餘 80 組與 SquareSparse 全平。兩個原生起點不變。考慮 H 少改 24 個分配，未再省步 | [擺放消融與完整時間](placement_ties_2026-12-31/README_ZH.md) |
| 只看當下能省掉等待嗎？ | Compact 換輔助格 8 勝，再准讓路一次共 12 勝、108 平。SquareSparse 120 平。兩個原生擺放仍為 96 步 | [三組完整編譯與決策證據](causal_helper_2026-12-30/README_ZH.md) |
| 固定位置，路由還能省幾步？ | 原生分配均已達 96 步。Compact 的 120 種分配中 12 種省 1 步，SquareSparse 全平。鎖住全部 CX 路徑仍可重現 | [完整時間、證明與重播](placement_windows_2026-12-29/README_ZH.md) |
| 禁止 CX 中途下單 | 6×5 加法器固定按需分配，衝突只等 837 步、允許同步 831 步。逐一查同批所有前驅，28 份中 7 份比只等更短 | [分支、代價與重播](cx_boundary_2026-12-25/README_ZH.md) |
| 同一路徑只改製備時機 | 雙端暫存原生板統一方向兩份方案均 1133 → 1005 步，按需方案的同一條關鍵鏈有 64 次重疊。28 對離線消融合計 24 縮短、4 持平 | [時間、成本與證明](joint_trace_2026-12-24/README_ZH.md) |
| 同路徑下哪些 T 閘必須準時？ | 原生板統一方向的提早組，168 筆中 62 筆取用能延後，維持 1,005 步。可用庫存等待從 1 增至 108 格步 | [完整時間戳、條件與重播](interface_deadlines_2026-12-23/README_ZH.md) |
| 魔術態供應與校正回授都經暫存 | 28 次完整編譯。雙端下提早製備在 Simon 省 16 步、3_17_13 省 12、編碼器持平、同一加法器四種配置各省 128 | [完整時間與橋接電路](registered_feedback_2026-12-22/README_ZH.md) |
| 製備完成後隔一步才可用 | 原生 28 次全完成。暫存介面下 Simon 省 16 步、3_17_13 省 12 步、編碼器持平、加法器省 61–82 步 | [時間軸與埠 RTL](port_delivery_2026-12-21/README_ZH.md) |
| 各埠首次製備失敗 | 14 次原生編譯全通過。提前製備讓 Simon 少 16 步，原作者少 12 步，加法器少 86–218 步，編碼器平手 | [重試、工廠控制與關鍵路徑](cold_retry_2026-12-20/README_ZH.md) |
| 校正指令能否準時發出 | 54 筆凍結排程，RTL 與合成後模擬均通過。3_17_13 需 2 → 3 路，6×5 加法器需 5 → 4 路（δ = 0） | [控制器與逐步輸出](feedback_rtl_2026-12-19/README_ZH.md) |
| 含回授的跨來源驗證 | Simon 124 → 108、3_17_13 102 → 90、編碼器 32 持平。原作者電路同時回授需求 2 → 3 對 | [步數、編譯時間與資源](joint_transfer_2026-12-18/README_ZH.md) |
| 公開加法器含條件校正 | 支付校正一步，原生版圖 906 → 822、6×5 資料格 886 → 822，方向對照全平 | [回授時間、完整重排與重播](adder_correction_2026-12-17/README_ZH.md) |
| 公開 adder_n28，即時校正 | 28 個輸出，交錯方向 1 勝 3 平。提前製備四組各省 86–102 模型步 | [完整結果、程式與第 365 步出口](public_adder_2026-12-16/README_ZH.md) |
| 6×5 交錯邊界與單格 CX | 按需直連 10 → 19，兩組都達 143 步供應下限。僅採為小組開發測例 | [原路徑核對與完整重排](../reviews/adder_6x5_2026-12-15/README_ZH.md) |
| 同學提案審查與完整電路重排 | 同步量測、固定供應 96 → 84 模型步。三組隨機供應各 32 對，保留失利案例 | [資料、程式與方法判定](../reviews/peer_supply_2026-12-15/README_ZH.md) |
| 混合 H、CX 前驅與工廠競爭 | 原作者 3_17_13 的 TA 時間 120 → 115 步，qec_en 33 步持平。供應時機影響可行路徑 | [圖解與 reader.py 重播](native_mixed_supply_2026-12-15/README_ZH.md) · [實測](native_mixed_supply_2026-12-15/summary.json) |
| 讓 CNOT 與製備重疊 | 完整 Simon 同路徑 138 → 122 TA 步，編譯中位數 31.441 → 29.652 ms。單一開發來源，雙向重建全部起點 | [時間圖、程式與重播](native_supply_overlap_2026-12-14/README_ZH.md) · [實測](native_supply_overlap_2026-12-14/summary.json) |
| 原生reward／CPU接受上限：Simon | 同一完整來源與1CPU秒上限；原criticality138／gate-count142 TA步，3次wall median0.028972／0.028189s；每mode44orders／252pathcalls。22共同state pool一致，後續全域pool可分歧；原方法優勢4步，非本組新scheduler收益 | [實作、原碼差異與reader_v2](native_reward_cpu_2026-12-13/README_ZH.md) · [完整比較](native_reward_cpu_2026-12-13/summary.json) |
| 完整CCX公開來源：Simon | 24原操作→56事件／6outputs，138 TA steps／compile0.025684s；完整64×64operator與64joint effects、原macro DAG／全部lifetime通過。6個多tuple pool中只有2處真正gate choices；觀察需求政策event-DAG精確138，未作縮時比較，physical T不升格 | [實作、原碼diff、raw與重播](ta_ccx_2026-12-13/README_ZH.md) · [支援分母](ta_ccx_2026-12-13/support.json) |
| 完整終端Pauli回授：qec_sm | 保留14事件／3條件式X／5輸出，32完整POVM effects等價；兩個編碼基底各272TICK／d3，原來源warm compile23.198579s。量子component＋controller合成完整來源；classical latency未知，完整hybrid makespan為null；舊physical3/10不改寫 | [原碼差異、raw與只讀重播](native_terminal_feedback_2026-12-13/README_ZH.md) · [分母](native_terminal_feedback_2026-12-13/support.json) |
| 完整原作者含T來源／事前供應前推 | 36操作／16wires；native／舊bound／ready群三控制120／122／124 TA步，含相同shadow前推compile0.127757／0.117699／0.123165s。局部群52→48卻使critical CX／供應更晚，停止局部目標；54前推prefix／全部資源與完整unitary重播，physical T不升格 | [最新實測、原碼差異與raw](native_ready_group_2026-12-12/README_ZH.md) · [事件圖](ta_event_graph_2026-12-11/README_ZH.md) · [舊pool與計時](native_time_pool_2026-12-10/README_ZH.md) |
| 助教成本表的完整公開 S† 來源 | 119原操作／5輸出，原Compact與SquareSparse皆96 TA time steps＝模型DAG下界；10個signed generators／32個joint輸出機率精確一致，並行保留。採納S†完整來源支持，停止此來源調參 | [實測、raw與只讀重播](ta_complete_2026-12-09/README_ZH.md) |
| 助教指定 time-step 成本 | 完整 qec_en_n5：33 time steps、compile 0.008977 s；30 原操作／5 輸出、cold magic 準備10＋運送2＋T1＋10CX×2。原碼與新模式關閉的 hash／counts／RNG 一致。這是指定模型實作，不與舊 Stim 時間互換 | [成本、程式差異、raw／重播](ta_cost_2026-12-09/README_ZH.md) |
| 編譯前 clock gate：先判斷是否有時間訊號 | 39 份既有完整電路的事件／時鐘／完整 data lifetime 精確對上；新固定 6q graph-state 兩份原生候選皆預測 1106 moments＝profile DAG 下界，依預先規則停止。新 source 是 precompile-only，未增加 physical 覆蓋 | [工具、raw 與重播](native_time_2026-12-08/README_ZH.md) |
| 最新完整公開來源：MQT graph-state | 保留 13 原操作／4 輸出；18 次 ideal compile、兩份互異完整幾何；ancilla 路徑面數總和 60→44。三控制同為 699 TICK／700 moments，達固定 profile 下界；保留資源取捨，停止此例縮時調參 | [方法與圖](../docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [raw／重播](native_graphstate_2026-12-07/README_ZH.md) |
| 完整原始隨機輸出：LPN | 保留 16 原操作／5 輸出與全部 lifetime；7 個完整 boundary cases 覆蓋 10 個 source generators；原輸出分布精確核對。426 TICK；兩個 CX 共 target，採納支援，不當競爭排程收益 | [方法](../docs/NATIVE_LPN_READOUT_2026-12-06_ZH.md) · [raw／重播](native_lpn_2026-12-06/README_ZH.md) |
| 受限移動／X-Z 狀態操作：hs4 | 原 636 TICK 無移動基準保留；gallery move-rotation 的 compact 版本 678、padded 699 TICK。完成狀態／後續 source gates／操作成本資格；這些動作未優於原基準 | [操作與成本](../docs/NATIVE_REORIENTATION_2026-12-05_ZH.md) · [compact raw／重播](native_reorientation_compact_2026-12-05/README_ZH.md) |
| 原作者基準可重現 | 原碼／trace 關閉／trace 開啟各 84 份完整 schedule hashes 一致；搜尋 counts／最終 RNG 亦核對 | [trace 契約](../docs/NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) · [raw／重播](native_trace_2026-11-30/README_ZH.md) |

完整 gate／output 支援範圍見 [active native 支援分母](native_time_2026-12-08/support.json)：新增 6q precompile-only 來源後為 10 份，frontend 5／10、完整 native ideal/readout 3／10；它不取代歷史其他 adapter 或 42-source intake 的分母。T／一般feedback等未完成完整physical支援的來源保留拒絕原因；新增terminal-Pauli extension另列1／10，完整classical latency未定，不改寫此舊profile。

## 原 SCMR 搜尋成果：保留成功，也分清方法

| 方法／範圍 | 既有結果 | 如何使用 |
|---|---|---|
| Two-step bounded 搜尋：原 Phase 1 | 固定 24 組 synthetic held-out 配對，相對 one-step 中位 routed depth −3.69%；16 勝／8 平／0 負 | [Phase 1 證據](../docs/phase1/PROGRESS_ZH.md)；是原 SCMR 抽象、每決策工作預算的結果，不是同 CPU 或完整 FT 時間收益 |
| 完整公開來源順序搜尋 | `3_17_13` Compact 的 Two48 相對 Author：6 勝／4 平／0 負，平均 25.6→25 slots；與 One48 全平。來源、其他持平設定、搜尋與時間帳全保留 | [完整來源與方法比較](original_objective_2026-11-30/README_ZH.md) · [完整 summary](original_objective_2026-11-30/summary.json) |
| Author＋Two：直接在原生搜尋加 next-front reward | synthetic 12 勝／6 平／6 負，中位深度 −0.55%、時間 1.115×；public 0／60／0、時間 1.063× | [reward-only 對照](author_native_two_2026-11-28/README_ZH.md)；保留為 development control，不預設啟用 |

One48／Two48 與 Author＋Two 的候選搜尋改動不同；[程式差異表](../docs/README.md)逐項對照。表中各批資料的 development／held-out 標籤保留當時原定義；已曝光來源對新假說一律當 development。

## 同學內容與歷史次要線

<details>
<summary>同學分支審查、封存 physical／DEM、早期結果（展開）</summary>

| 分區 | 入口 | 使用方式 |
|---|---|---|
| 同學 plan1202 | [審查與採納判定](../docs/PEER_PLAN1202_REVIEW_2026-12-02_ZH.md) | 模型重播、完整來源與 protocol 邊界分開 |
| 同學 XZ tactical／五份補件 | [XZ 審查](../docs/PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md) · [補件核對](../docs/PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md) | 保留可用 state／trace 介面與全部未吻合紀錄，不整支 merge |
| 同學T雙分支9e2e9a0 | [固定原碼、raw、證書與報告段落](../reviews/peer_t_2026-12-09/README_ZH.md) | 62／90TICK、30990／41801faults與局部d3精確重現；採納穩定子幾何／可視化，T資源／作用與S feedback待補，不當T已支持 |
| Readout／DEM 等次要研究 | [11/16 歷史計畫與證據連結](../docs/POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md) | 保留校準／完整 composition／held-out 門檻；例行工作不續跑 noisy pilot |
| Bell／hs4 完整 physical pilots | [Bell 日期紀錄](../docs/updates/2026-11-04.md) · [hs4 日期紀錄](../docs/updates/2026-11-02-public-hs4.md) | 歷史 noise／decoder／observable scope 各自獨立，不能當成新主線 FT makespan 收益 |
| 更早的研究紀錄 | [日期更新全集](../docs/updates/) · [原 Phase 1 重現說明](../docs/phase1/REPRODUCTION.md) | 依日期找原始設計、來源、raw 與停止結果 |
| 已交報告 | [presentations/](../presentations/) | 保留已交版本，不自動製作新簡報 |

</details>

## 一批結果只需先看哪些檔案

| 問題 | 先看 |
|---|---|
| 結論、勝平負與範圍？ | 該批 `README_ZH.md`、`summary.json` |
| 取樣／編譯前固定了什麼？ | `protocol.json`、`freeze.json`，以及該批 candidate／admission freeze |
| source／plan／ideal 是否可追溯？ | 該批 hash ledger／artifact hashes；名稱依該批 README |
| 原始 paths、事件、電路在哪？ | [legacy archives manifest](../archives/manifest.json)；graph-state 另用 [七段 manifest](native_graphstate_2026-12-07/archive_parts.json) |
| 執行量與計時？ | 該批 journal／timing／execution accounting，不把 reuse 當新執行 |
| 失敗或停止的批次？ | 相鄰 `stopped`／`preflight_failure`／attempt capsule 與該批說明；不得刪除補成成功 |

還原與重播使用[統一執行說明](../docs/README.md#執行方式)，再進各批的詳細命令。凍結檔案保留原路徑與 bytes，資料夾多不代表需要全部重跑。
