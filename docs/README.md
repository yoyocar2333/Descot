# 程式導覽與原碼差異

[哪些擺放不必繼續試走](../results/placement_stop_2027-01-02/README_ZH.md) · [提前停止與略過條件](../results/placement_stop_2027-01-02/stop.patch) · [重播及編譯](../results/placement_stop_2027-01-02/run_stop.py)

[九份完整電路的擺放實測](../results/placement_transfer_2027-01-01/README_ZH.md) · [實驗與重播](../results/placement_transfer_2027-01-01/run_transfer.py) · [路徑、匹配和完整邏輯驗證](../results/placement_transfer_2027-01-01/audit_transfer.py)

[原生擺放平手時怎麼選](../results/placement_ties_2026-12-31/README_ZH.md) · [原生 mapper 差異](../results/placement_ties_2026-12-31/mapper.patch) · [兩條 CX 試走](../results/placement_ties_2026-12-31/placement.py) · [獨立讀回](../results/placement_ties_2026-12-31/check_ties.py)

[S† 和 CX 如何共用空格](../results/causal_helper_2026-12-30/README_ZH.md) · [兩行時鐘改動](../results/causal_helper_2026-12-30/local.patch) · [即時選擇](../results/causal_helper_2026-12-30/helper.py) · [獨立查核](../results/causal_helper_2026-12-30/phase_audit.py)

[固定位置的並行條件與最短時間](../results/placement_windows_2026-12-29/README_ZH.md) · [原生路由後的檢查程式](../results/placement_windows_2026-12-29/windows.py) · [獨立驗證](../results/placement_windows_2026-12-29/flow.py)

[T 聯合量測與工廠重試](../reviews/peer_supply_2026-12-15/README_ZH.md) · [Joint 程式](../reviews/peer_supply_2026-12-15/joint.py)。隔離檢驗同步走廊與機率供應，保留逐格版本。

[回首頁](../README.md) · [結果總覽](../results/README.md)

**[12/15 逐閘檢查 T 前驅](../results/native_mixed_supply_2026-12-15/mixed.py#L33-L61)**。沿用原生搜尋及原製備規則，接通混合 H、CX 前驅。原作者電路 120 → 115 步，完整 qec_en 33 步持平。[從庫存和格位重播兩組結果](../results/native_mixed_supply_2026-12-15/README_ZH.md)

**12/14 的改動在 [SupplyClock.launch](../results/native_supply_overlap_2026-12-14/overlap.py#L45-L55)**。保留原生選路與評分，讓工廠提早開始製備。完整 Simon 的助教模型時間由 138 降到 122 步。[時間圖、原碼與驗證](../results/native_supply_overlap_2026-12-14/README_ZH.md)

**最新原生控制與CPU契約：**[criticality138／gates_routed142](../results/native_reward_cpu_2026-12-13/README_ZH.md)直接用原reward_name、原driver／enumeration-SA／path與固定TA backend，新增process-CPU接受上限與完整pool記錄；相同1CPU秒上限不等於相同CPU實耗。只讀重播請用該批reader_v2，凍結舊reader與停止raw保留。

**最新完整CCX增量：**[Simon24→56事件／6輸出](../results/ta_ccx_2026-12-13/README_ZH.md)直接重用原生mapping／driver／enumeration-SA／path與凍結TA compiler；新增標準CCX frontend與完整複數operator／macro依賴驗證，不改reward。實測138 TA steps，完整時間／資源圖可重播；physical T未升格。

**最新完整回授增量：**[終端Pauli controller與完整來源](../results/native_terminal_feedback_2026-12-13/README_ZH.md)保留qec_sm全部14事件／3guards／5輸出，32個POVM effects零誤差；量子component沿用原生driver／兩個既有patch／path bridge，沒有新reward。新增程式與raw集中一個結果目錄，原碼diff、272TICK與完整時間未知的界線都在同一入口。

**最新事前原生前推增量：**[完整16-wire、三控制120／122／124步與停止判定](../results/native_ready_group_2026-12-12/README_ZH.md)從當前state複製cold供應／pending／XZ與租用，前推原native policy以預測ready群完成，決策不讀未來raw。局部完成較早仍延後critical CX；採納前推／成本帳，停止此目標。原native／舊bound控制完整timeline逐byte重現，沒有改預設scheduler。[先前完整事件圖](../results/ta_event_graph_2026-12-11/README_ZH.md)與[原碼hook差異](../results/native_time_pool_2026-12-10/README_ZH.md)仍在原路徑。

**完整公開 S† 已接通：**[119原操作／5輸出，96-step下界與停止判定](../results/ta_complete_2026-12-09/README_ZH.md)。這批直接重用下方TA原碼patch／compiler，不再增生搜尋器。最新只讀重播為 `.venv/bin/python results/ta_complete_2026-12-09/verify.py`，同時核對舊runtime／TA raw；舊快照包含的五個導航頁依原publication commit核對，讓入口仍可維護而不改舊manifest。

**最新助教成本表：**[實作與原碼 diff](../results/ta_cost_2026-12-09/README_ZH.md)；入口 `.venv/bin/python -m ta_cost.run`，程式集中於 [ta_cost/](../ta_cost/)。此模式在隔離原碼套用 trace 後接 TA patch，**不再疊舊 port-state patch**。舊兩 patch、physical backend 與全部結果保留。

## 原作者與本組的界線

**原生 DASCOT 是主幹，我們在其上加觀測、狀態與 backend 連接；沒有重寫整套路由器。** 原始碼固定在 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。目前直接原碼 patch 都作用於 `src/wisq/sarouting.py`；外接工具則在本 repo。

| 部分 | 原始 DASCOT／wisq | 本組沿用或修改 | 實際位置 |
|---|---|---|---|
| Mapping／layout | 作者 architecture、mapping 流程 | 沿用作者介面／凍結 mapping；隔離 routing 比較時固定 layout，不把 mapping 改善混入 | [core.py](../core.py)、[run_original_objective.py](../run_original_objective.py) |
| Routing driver | `sim_anneal_route` 逐 front 排程 | 沿用主迴圈，增加可選 `trace` 與 `front_state` | 下方兩個 patch |
| 候選搜尋 | `best_realizable_set_found` 的 enumeration／SA | 原生主線保留；目前 X/Z state patch 沒有替換候選產生器或 SA 接受規則 | [原作者函式](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L209) |
| 路徑 | `try_order`／`route_gate`，排除佔用頂點後 Dijkstra | 沿用 path primitive；可依當前方向 state 改 control／target 的合法端口集合 | [native_port_state.py](../native_port_state.py)、port-state patch |
| 原 reward | `criticality_fast` 回傳當前排入 gates 的 criticality 正總和，搜尋偏好較大的值；不是單純 gate 數 | 預設保留；原作者就有固定方向端口約束，不能算成本組新發明 | [原作者 reward](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L168) |
| 完整來源 | 原 SCMR routing gates／slots 抽象 | 另保留完整 H／X／CX／CZ 展開、barrier、量測與 classical dependencies，綁 source IDs | [run_public_audit.py](../run_public_audit.py)、[native_graphstate.py](../native_graphstate.py) |
| 編碼操作與時間 | 此原生 routing driver 不產生我們使用的 TQEC 完整編碼電路 | 接 actual native XY、完整中間 footprint／lifetime／等待與 TQEC 編譯結果；分開報 SCMR slots 和實際事件時鐘 | [native_port_state.py](../native_port_state.py)、[native_ft_timeline.py](../native_ft_timeline.py) |
| 正確性與輸出 | 原排程合法性 | 增加完整來源／相位／位置／原始隨機輸出及宣告 fault-set 的驗證 | [native_random_readout.py](../native_random_readout.py)、[native_fault_distance.py](../native_fault_distance.py) |

主幹呼叫順序仍是 `sim_anneal_route → best_realizable_set_found → try_order → route_gate`。完整來源 state 在每個 front 進入；選中的原生 paths 再送入編碼事件模型。**H 是 source gate；data-patch identity rotation 是另一種操作；ancilla 路徑轉彎也不等於 data-patch rotation。**

上述是直接核對 pinned 原碼與本組現有實作後的對照，不是宣稱整個作者 CLI 都被我們原封不動執行。Upstream `sat_scmr.py` 未修改；這兩個 patch 不新增或修改 SAT clauses。TQEC graph／compiler 與已知 patch 操作屬上游工作，本組新增的是接線、狀態帳、比較與驗證介面。

## 既有 trace／port-state 兩個 patch

| 套用順序 | 改哪個函式 | 具體內容 | 原本模式 |
|---|---|---|---|
| 1：[trace patch](../patches/wisq-native-trace-v1.patch) | `sim_anneal_route` | 15 行 additions；新增 `trace=None`，記錄 ready／selected／remaining、paths 與搜尋次數 | 未提供 trace 時不記錄；不換 reward／搜尋 |
| 2：[port-state patch](../patches/wisq-native-port-state-v1.patch) | `route_gate`、`sim_anneal_route` | 15 additions／2 deletions；新增 `front_state=None`；有 orientation state 時切換 X/Z 合法端口 | 未提供 state 時仍用作者原 control-vertical／target-horizontal 端口 |

第二個 patch 接在第一個之後。兩者合計只改 `sarouting.py` 的兩個函式；沒有改 `best_realizable_set_found`、`try_order`、`criticality_fast` 或 mapping 原始碼。既有[252 次完整原生基準執行](../results/native_trace_2026-11-30/README_ZH.md)及[default／state 接線對照](NATIVE_PORT_STATE_2026-12-02_ZH.md)是原本模式的證據，不是本次整理新跑的實驗。

要給助教看改動，先開這兩份 patch，再看 [native_port_state.py](../native_port_state.py) 的 `FrontState`、`lower_native`、`graph_native`；不需要先翻全部歷史 runners。

## Author、Author＋Two、One48／Two48 為何分開

| 名稱 | 真正改動 | 對應程式 | 應如何解釋 |
|---|---|---|---|
| Author | 作者原生 enumeration／SA、criticality 與 path primitive；研究 wrapper 記帳並固定 RNG 政策 | [run_original_objective.py::route](../run_original_objective.py)、[saturation.py::routing_hooks](../saturation.py) | 控制組；不是「沒有依賴意識」的簡化方法 |
| Author＋Two | 在原生搜尋內以 callback 把 R1 加上一次 next-front rollout；沿用原 driver／搜尋架構 | [author_two_step.py::FrontReward.score／author_reward_hooks](../author_two_step.py) | **這是已有的「在原作者上改 two-step」實作**。Reward 改變也可能改後續 SA 軌跡；同 native 參數不等於同 CPU |
| One48／Two48 | 自訂 bounded order stream 與工作預算，呼叫原 `try_order`／`route_gate` | [lookahead.py::candidate_orders／Engine.choose](../lookahead.py)、[SCORE_SPEC.md](../SCORE_SPEC.md) | 另一套候選搜尋控制；不能把其收益都歸功於只改 reward |
| graph-state 升／降冪控制 | 先完整執行原搜尋，再從它實際試過的 orders 選結構控制 | [native_graphstate.py::native_order_control](../native_graphstate.py) | 目前用來比較幾何；不是新的 time-aware reward，也不是 Author＋Two |

既有成功結果與各方法的完整勝平負見[結果總覽](../results/README.md)。後續改善優先在原生搜尋做一個小增量；One48／Two48 繼續作獨立控制。目前沒有把新的 time-aware reward 設為預設，也沒有預設 L-turn 懲罰。

## 按功能找檔案

| 要讀／修改的功能 | 核心檔案 | 深入證據 |
|---|---|---|
| 原生 trace 與小 patch | [native_trace.py](../native_trace.py)、[patches/](../patches/) | [trace 契約](NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) |
| X/Z state、actual native path 與 source DAG | [native_port_state.py](../native_port_state.py) | [端口與實際 XY](NATIVE_PORT_STATE_2026-12-02_ZH.md) |
| 完整操作時間／讀出記錄對應 | [native_ft_timeline.py](../native_ft_timeline.py)、[native_moving_front.py](../native_moving_front.py) | [完整時間軸](NATIVE_FT_TIMELINE_2026-12-02_ZH.md) |
| 編譯前 clock／DAG 下界與停止門檻 | [native_clock.py::estimate](../native_clock.py)；原生 driver／搜尋不變 | [39 份 emitted timeline 對照、新完整 6q 來源與停止決策](../results/native_time_2026-12-08/README_ZH.md) |
| 有 backend 依據的受限移動／轉向 | [native_identity_move.py](../native_identity_move.py)、[native_reorientation.py](../native_reorientation.py)、[native_reorientation_compact.py](../native_reorientation_compact.py) | [實際操作與原 gallery 成本](NATIVE_REORIENTATION_2026-12-05_ZH.md) |
| 完整隨機輸出與故障資格 | [native_random_readout.py](../native_random_readout.py)、[native_fault_distance.py](../native_fault_distance.py) | [LPN 完整輸出](NATIVE_LPN_READOUT_2026-12-06_ZH.md) |
| CZ 完整來源與原生 order 控制 | [native_graphstate.py](../native_graphstate.py)、[run_native_graphstate.py](../run_native_graphstate.py) | [graph-state 方法與原文](NATIVE_GRAPHSTATE_2026-12-07_ZH.md) |
| 原生 reward-only lookahead 對照 | [author_two_step.py](../author_two_step.py)、[run_author_native_two.py](../run_author_native_two.py) | [Author＋Two 原始結果](../results/author_native_two_2026-11-28/README_ZH.md) |
| 原生已試候選的時間score與事前資源前推 | [forecast／chooser](../results/native_ready_group_2026-12-12/run.py)，沿用原native搜尋，額外future path工作另帳；[舊bound](../results/native_time_pool_2026-12-10/run.py)保留 | [完整來源、凍結預算、三控制與停止](../results/native_ready_group_2026-12-12/README_ZH.md) |
| 完整按需供應／critical-path事件圖 | [replay／event_graph／longest](../results/ta_event_graph_2026-12-11/run.py)；直接沿用原ready subset與已存paths | [五來源、無錨點證書與排序失準機制](../results/ta_event_graph_2026-12-11/README_ZH.md) |

`run_*.py` 通常是批次執行；`verify_*.py`／`report_*.py` 是各自里程碑的核對或報表，仍須讀該次 README 確認是否有額外計算。`results/<批次>/` 中的腳本屬該批凍結／後處理，不必逐份當成新的主程式。這些分類是閱讀順序，不是聲稱所有舊模組已合併成單一新 scheduler。

## 執行方式

只看成果：從[結果總覽](../results/README.md)開 summary、圖與方法文件即可，不需要先跑 `setup.sh`。它會安裝依賴、還原 legacy archives 並執行完整 tests；不是只開啟一張圖的指令。

需要既有結果的完整重播時，先建立 Python 3.12 環境：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
```

graph-state 的原 ZIP 使用七段無損封存，須另外還原：

```bash
.venv/bin/python results/native_graphstate_2026-12-07/restore_snapshot.py
.venv/bin/python results/native_graphstate_2026-12-07/verify_exact.py
.venv/bin/python results/native_graphstate_2026-12-07/analyze.py --verify
```

這組命令還原並核對已有結果，不執行新 routing／physical compile／Monte Carlo。`verify_exact.py` 仍會做 exact phase／fault-support／distribution 重播，並非零計算；它是該批既有重播工具，詳細記帳見[該批 README](../results/native_graphstate_2026-12-07/README_ZH.md)。

若要檢視原碼 patch，以下建立新的隔離副本；目標目錄已存在時先改用另一個新路徑：

```bash
git clone https://github.com/qqq-wisc/wisq.git ../external/wisq-review
git -C ../external/wisq-review checkout --detach 97c12a5e22cf16e37288c60a0a5735c58c6fe8ca
git -C ../external/wisq-review apply "$PWD/patches/wisq-native-trace-v1.patch"
git -C ../external/wisq-review apply "$PWD/patches/wisq-native-port-state-v1.patch"
git -C ../external/wisq-review diff --stat
git -C ../external/wisq-review diff -- src/wisq/sarouting.py
```

不要在這一步執行 fresh runners，也不要覆寫原先的 upstream checkout。要重做研究批次，使用各批 README 的 prepare／run 流程及全新輸出目錄。

## 歷史文件與參考資料

<details>
<summary>原計畫、文獻、同學審查與舊首頁（需要時展開）</summary>

- [目前方向](POST_REPORT_DIRECTION_2026-11-30_ZH.md)優先；[11/16 計畫](POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md)、[原 ROADMAP](ROADMAP_2026-11-09_ZH.md)、[原 benchmark／novelty 計畫](BENCHMARK_AND_NOVELTY_PLAN_ZH.md)保留歷史及未完成門檻；舊日期不是未來截止日。
- [文獻差異紀錄](RELATED_WORK_2026-11-16_GATE_ZH.md)：lookahead、方向／時間感知、已知 Pauli 傳播均不能因改名而稱首創。
- 同學內容：[plan1202](PEER_PLAN1202_REVIEW_2026-12-02_ZH.md)、[XZ tactical](PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md)、[五份補件](PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md)。原分支與審查快照保留，沒有整支合併。
- 同學最新T內容：[9e2e9a0固定commit審查](../reviews/peer_t_2026-12-09/README_ZH.md)。62／90 TICK與兩份局部distance3全重現；目前raw為無magic state／無feedforward的穩定子電路，第二份多H而非S。可用報告段落與完整T最低驗收門檻集中於該頁，主線T支持不升格。
- [日期更新全集](updates/)供追溯；[整理前完整首頁](https://github.com/yoyocar2333/Descot/blob/7b4cd7e0dd6843e566c3b89384f589d5a8687c91/README.md)保留原連結與歷史命令，不另複製一份。
- 原作者：[DASCOT 論文 v3](https://arxiv.org/abs/2311.18042v3)／[DOI](https://doi.org/10.1145/3720416)；[pinned wisq 原碼](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。
- Backend：[TQEC pinned revision](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb)；操作時間來源及 O3LS／Litinski 對照見[目前方向的時間定義](POST_REPORT_DIRECTION_2026-11-30_ZH.md#time-step不能只改標籤)。

</details>

12/07 入口整理當時只更新入口／說明與後續維護規則：0 新研究 routing、0 physical compilations、**0 new shots**；後續增量以本頁開頭與各批結果為準。

12/07 入口整理當時的驗證（Python 3.12.16）：三頁共 100 個本地連結／錨點通過；目前 protocol 的 133 份 runtime hashes 不變。兩 patch 依序套入全新 pinned wisq 副本成功，合計 30 additions／2 deletions、只改兩個函式；移除 trace additions 後的 AST 與原碼相同。這是本次實際執行的文件／patch 檢查，不另稱重跑完整研究測試或基準實驗。
