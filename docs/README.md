# 程式導覽與原碼差異

[回首頁](../README.md) · [結果總覽](RESULTS.md)

本頁為展示導覽；程式連結固定到完整研究快照 `917ff3d`，兩份原碼 patch 在本分支保留完全相同的 bytes。

## 原作者與本組的界線

**原生 DASCOT 是主幹，我們在其上加觀測、狀態與 backend 連接；沒有重寫整套路由器。** 原始碼固定在 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。目前直接原碼 patch 都作用於 `src/wisq/sarouting.py`；外接工具則在本 repo。

| 部分 | 原始 DASCOT／wisq | 本組沿用或修改 | 實際位置 |
|---|---|---|---|
| Mapping／layout | 作者 architecture、mapping 流程 | 沿用作者介面／凍結 mapping；隔離 routing 比較時固定 layout，不把 mapping 改善混入 | [core.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/core.py)、[run_original_objective.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/run_original_objective.py) |
| Routing driver | `sim_anneal_route` 逐 front 排程 | 沿用主迴圈，增加可選 `trace` 與 `front_state` | 下方兩個 patch |
| 候選搜尋 | `best_realizable_set_found` 的 enumeration／SA | 原生主線保留；目前 X/Z state patch 沒有替換候選產生器或 SA 接受規則 | [原作者函式](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L209) |
| 路徑 | `try_order`／`route_gate`，排除佔用頂點後 Dijkstra | 沿用 path primitive；可依當前方向 state 改 control／target 的合法端口集合 | [native_port_state.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_port_state.py)、port-state patch |
| 原 reward | `criticality_fast` 回傳當前排入 gates 的 criticality 正總和，搜尋偏好較大的值；不是單純 gate 數 | 預設保留；原作者就有固定方向端口約束，不能算成本組新發明 | [原作者 reward](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L168) |
| 完整來源 | 原 SCMR routing gates／slots 抽象 | 另保留完整 H／X／CX／CZ 展開、barrier、量測與 classical dependencies，綁 source IDs | [run_public_audit.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/run_public_audit.py)、[native_graphstate.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_graphstate.py) |
| 編碼操作與時間 | 此原生 routing driver 不產生我們使用的 TQEC 完整編碼電路 | 接 actual native XY、完整中間 footprint／lifetime／等待與 TQEC 編譯結果；分開報 SCMR slots 和實際事件時鐘 | [native_port_state.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_port_state.py)、[native_ft_timeline.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_ft_timeline.py) |
| 正確性與輸出 | 原排程合法性 | 增加完整來源／相位／位置／原始隨機輸出及宣告 fault-set 的驗證 | [native_random_readout.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_random_readout.py)、[native_fault_distance.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_fault_distance.py) |

主幹呼叫順序仍是 `sim_anneal_route → best_realizable_set_found → try_order → route_gate`。完整來源 state 在每個 front 進入；選中的原生 paths 再送入編碼事件模型。**H 是 source gate；data-patch identity rotation 是另一種操作；ancilla 路徑轉彎也不等於 data-patch rotation。**

上述是直接核對 pinned 原碼與本組現有實作後的對照，不是宣稱整個作者 CLI 都被我們原封不動執行。Upstream `sat_scmr.py` 未修改；這兩個 patch 不新增或修改 SAT clauses。TQEC graph／compiler 與已知 patch 操作屬上游工作，本組新增的是接線、狀態帳、比較與驗證介面。

## 直接改原碼的兩個 patch

| 套用順序 | 改哪個函式 | 具體內容 | 原本模式 |
|---|---|---|---|
| 1：[trace patch](../patches/wisq-native-trace-v1.patch) | `sim_anneal_route` | 15 行 additions；新增 `trace=None`，記錄 ready／selected／remaining、paths 與搜尋次數 | 未提供 trace 時不記錄；不換 reward／搜尋 |
| 2：[port-state patch](../patches/wisq-native-port-state-v1.patch) | `route_gate`、`sim_anneal_route` | 15 additions／2 deletions；新增 `front_state=None`；有 orientation state 時切換 X/Z 合法端口 | 未提供 state 時仍用作者原 control-vertical／target-horizontal 端口 |

第二個 patch 接在第一個之後。兩者合計只改 `sarouting.py` 的兩個函式；沒有改 `best_realizable_set_found`、`try_order`、`criticality_fast` 或 mapping 原始碼。既有[252 次完整原生基準執行](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/native_trace_2026-11-30/README_ZH.md)及[default／state 接線對照](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_PORT_STATE_2026-12-02_ZH.md)是原本模式的證據，不是本次整理新跑的實驗。

要給助教看改動，先開這兩份 patch，再看 [native_port_state.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_port_state.py) 的 `FrontState`、`lower_native`、`graph_native`；不需要先翻全部歷史 runners。

## Author、Author＋Two、One48／Two48 為何分開

| 名稱 | 真正改動 | 對應程式 | 應如何解釋 |
|---|---|---|---|
| Author | 作者原生 enumeration／SA、criticality 與 path primitive；研究 wrapper 記帳並固定 RNG 政策 | [run_original_objective.py::route](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/run_original_objective.py)、[saturation.py::routing_hooks](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/saturation.py) | 控制組；不是「沒有依賴意識」的簡化方法 |
| Author＋Two | 在原生搜尋內以 callback 把 R1 加上一次 next-front rollout；沿用原 driver／搜尋架構 | [author_two_step.py::FrontReward.score／author_reward_hooks](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/author_two_step.py) | **這是已有的「在原作者上改 two-step」實作**。Reward 改變也可能改後續 SA 軌跡；同 native 參數不等於同 CPU |
| One48／Two48 | 自訂 bounded order stream 與工作預算，呼叫原 `try_order`／`route_gate` | [lookahead.py::candidate_orders／Engine.choose](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/lookahead.py)、[SCORE_SPEC.md](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/SCORE_SPEC.md) | 另一套候選搜尋控制；不能把其收益都歸功於只改 reward |
| graph-state 升／降冪控制 | 先完整執行原搜尋，再從它實際試過的 orders 選結構控制 | [native_graphstate.py::native_order_control](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_graphstate.py) | 目前用來比較幾何；不是新的 time-aware reward，也不是 Author＋Two |

既有成功結果與各方法的完整勝平負見[結果總覽](RESULTS.md)。後續改善優先在原生搜尋做一個小增量；One48／Two48 繼續作獨立控制。目前沒有把新的 time-aware reward 設為預設，也沒有預設 L-turn 懲罰。

## 按功能找檔案

| 要讀／修改的功能 | 核心檔案 | 深入證據 |
|---|---|---|
| 原生 trace 與小 patch | [native_trace.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_trace.py)、[patches/](https://github.com/yoyocar2333/Descot/tree/917ff3d0662304f9e85c3a0036780456f909344d/patches) | [trace 契約](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) |
| X/Z state、actual native path 與 source DAG | [native_port_state.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_port_state.py) | [端口與實際 XY](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_PORT_STATE_2026-12-02_ZH.md) |
| 完整操作時間／讀出記錄對應 | [native_ft_timeline.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_ft_timeline.py)、[native_moving_front.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_moving_front.py) | [完整時間軸](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_FT_TIMELINE_2026-12-02_ZH.md) |
| 有 backend 依據的受限移動／轉向 | [native_identity_move.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_identity_move.py)、[native_reorientation.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_reorientation.py)、[native_reorientation_compact.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_reorientation_compact.py) | [實際操作與原 gallery 成本](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_REORIENTATION_2026-12-05_ZH.md) |
| 完整隨機輸出與故障資格 | [native_random_readout.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_random_readout.py)、[native_fault_distance.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_fault_distance.py) | [LPN 完整輸出](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_LPN_READOUT_2026-12-06_ZH.md) |
| CZ 完整來源與原生 order 控制 | [native_graphstate.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/native_graphstate.py)、[run_native_graphstate.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/run_native_graphstate.py) | [graph-state 方法與原文](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md) |
| 原生 reward-only lookahead 對照 | [author_two_step.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/author_two_step.py)、[run_author_native_two.py](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/run_author_native_two.py) | [Author＋Two 原始結果](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/results/author_native_two_2026-11-28/README_ZH.md) |

`run_*.py` 通常是批次執行；`verify_*.py`／`report_*.py` 是各自里程碑的核對或報表，仍須讀該次 README 確認是否有額外計算。`results/<批次>/` 中的腳本屬該批凍結／後處理，不必逐份當成新的主程式。這些分類是閱讀順序，不是聲稱所有舊模組已合併成單一新 scheduler。

## 執行方式

本封面分支供閱讀與 review；實際程式、依賴與凍結資料在完整研究分支。請另開工作目錄執行：

```bash
git clone --branch research/2026-11-16-problem-driven --single-branch https://github.com/yoyocar2333/Descot.git Descot-research
cd Descot-research
```

接著依[完整執行／還原／重播說明](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/README.md#執行方式)操作。只閱讀封面不需要安裝依賴，不會觸發新實驗。原碼 review 先看本分支保留的兩份 patch，進一步開發仍從 pinned 原生 DASCOT 做小改動。

## 歷史文件與參考資料

<details>
<summary>原計畫、文獻、同學審查與舊首頁（需要時展開）</summary>

- [目前方向](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md)優先；[11/16 計畫](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md)、[原 ROADMAP](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/ROADMAP_2026-11-09_ZH.md)、[原 benchmark／novelty 計畫](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/BENCHMARK_AND_NOVELTY_PLAN_ZH.md)保留歷史及未完成門檻；舊日期不是未來截止日。
- [文獻差異紀錄](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/RELATED_WORK_2026-11-16_GATE_ZH.md)：lookahead、方向／時間感知、已知 Pauli 傳播均不能因改名而稱首創。
- 同學內容：[plan1202](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_PLAN1202_REVIEW_2026-12-02_ZH.md)、[XZ tactical](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md)、[五份補件](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md)。原分支與審查快照保留，沒有整支合併。
- [日期更新全集](https://github.com/yoyocar2333/Descot/tree/917ff3d0662304f9e85c3a0036780456f909344d/docs/updates)供追溯；[整理前完整首頁](https://github.com/yoyocar2333/Descot/blob/7b4cd7e0dd6843e566c3b89384f589d5a8687c91/README.md)保留原連結與歷史命令，不另複製一份。
- 原作者：[DASCOT 論文 v3](https://arxiv.org/abs/2311.18042v3)／[DOI](https://doi.org/10.1145/3720416)；[pinned wisq 原碼](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。
- Backend：[TQEC pinned revision](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb)；操作時間來源及 O3LS／Litinski 對照見[目前方向的時間定義](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md#time-step不能只改標籤)。

</details>


第三方授權：[wisq](../patches/THIRD_PARTY_WISQ_LICENSE.txt) · [TQEC](../patches/THIRD_PARTY_TQEC_LICENSE.txt)。
