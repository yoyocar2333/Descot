# 原生 DASCOT 的編譯前時間門檻

2026-12-08，Asia/Taipei。[回結果總覽](../README.md) · [程式差異導覽](../../docs/README.md)

本輪新增 [native_clock.estimate](../../native_clock.py)：把已驗證 profile 的完整原生 plan／paths 轉成編譯前 clock、完整 source events、data lifetime／等待與保守 ancilla reservations，並計算同一 source DAG 的加權 critical-path 下界。它用來先排除沒有縮時空間的案例，**不是新的候選搜尋器或預設 time-aware reward**。原 driver／enumeration-SA／mapping policy／Dijkstra 與既有兩 patch 皆沿用。

## 實際執行與判定

- **39／39 份既有 emitted timelines 精確對上**：graph-state 27、LPN 7、actual-native-XY hs4 5，涵蓋事件起訖／readout-ready 時間、SCMR／H／block-z／TICK、全部 data lifetime／等待帳。[逐筆校準證據](calibration.json)記錄原 archive、source 與 timeline hashes；basis／alias 不算獨立應用。這是讀舊 compiled raw 的獨立 clock prediction，沒有重做 compile／phase／fault scans。
- [admission](admission.json)在生成新來源／routing 前固定 **MQT graph-state 6q、degree3、seed1**、Author／native降冪兩控制與停止規則。原 generator b57dd56、原函式本體／license 全保留在 [source/](source/)，只省略 registry plumbing。完整來源 **6H＋9CZ＋barrier＋6M＝22操作／6輸出**；全部 CZ 精確 H-CX-H 展開，保留24H／9CX／barrier／6M，共40事件及所有 original macro predecessors。獨立 CZ matrix 與 expanded tableau（含相位）一致；不是截取 kernel。
- **1 次 default hash control＋2 次新完整 native routes**完成。原 default hash 對上；兩新候選各保留全部 native trials／selected paths／front state。五 fronts 為 **1／2／3／2／1**，各15 native order evaluations、35 gate-route calls；所有 ready gates 都能同層路由。升級到三個 ready CX 仍未造成排程內容競爭，不能把「三個 ready」直接當方法可改善的證據。
- 兩條完整 path 方案不同，但同為 **11×70＋5×63＋21＝1106 predicted emitted moments**，恰等於此 fixed profile／非抵銷 CZ 分解／macro DAG 的下界。依事前 gate **停止此來源的縮時權重／seed／L-turn 探索，不新增 physical compile**，也不換來源／layout 救結果。

| 欄位 | Author | native降冪 | 意義 |
|---|---:|---:|---|
| 原生 SCMR time steps | 5 | 5 | 實際 native schedule |
| H layers／template block-z | 11／48 | 11／48 | 完整 lowering plan |
| predicted emitted moments | 1106 | 1106 | 校準 profile 下的預測，**不是新 compiled-circuit 實測** |
| predicted Stim TICK | 1105 | 1105 | 僅 estimator 輸出；新案實際 Stim TICK＝null |
| profile DAG bound／gap | 1106／0 | 1106／0 | 條件式 lower bound，不是任意 LS protocol 全域最優 |
| data patch·moments／protected idle | 6636／3696 | 6636／3696 | 同一預測時鐘的全生命週期帳 |
| ancilla path faces 總和 | 107 | 105 | 不等於 peak 晶片容量 |
| full contact bends 總和 | 42 | 44 | bends 更多而 clock 不變；不加每彎任意時間 |
| 保守全gate ancilla face·moments | 6741 | 6615 | 完整 path footprint 保留整個63-moment CX stage，非最小實體 ancilla lifetime |
| LS τ／QEC rounds／ns | null | null | 無已驗證換算 |
| actual ideal／noisy／DEM hashes | null | null | 本新案未做 physical compilation／取樣 |

固定 board17×17、spacing3、對角 mapping、無 magic factory（來源沒有T），原有並行候選及無額外 cap 模式保留。Board 是宣告的 backend-native 模型資源，不是真晶片容量。Terminal classical processing seconds 亦未校準。全部 raw paths、source DAG 與保守 reservations 都在本目錄，沒有用抽象最短深度或模型時間冒充完整 FT／decoded-error 改善。

[新完整來源的支援帳](support.json)保留舊9來源原紀錄，再加入本案：**frontend5／10、native ideal/readout3／10**，新6q只到 native lowering／precompile prediction；未驗證其完整 physical channel、原始6輸出分布或 fault distance。39份舊 circuit 對照不會把新案自動升格為 qualified。T／feedback拒絕與歷史42-source intake、其他adapter分母都保留。整個 graph-state 家族只作 development；reserved Qiskit家族及 noisy labels未開封。

## 時間模型與安全界線

`profile.json`明示 pinned TQEC50fa221／backend檔hashes、k1、block-temporal-height(2,-1)、spacing3、reschedule策略及 H70／CX63／terminal M21、X與barrier0。這是指定 H-first／all-data-live profile 的 empirical emitted clock，不是通用量子操作時間；不支援 movement／identity rotation／新 gate 就拒絕。Input 必須先經原 `lower_native` 的完整路徑合法性；estimator再核對完整IDs、DAG、state、全部footprint不重疊、data等待與readout依賴，不自行改路、串行化或丟gate。新幾何仍須用真正 emitted circuit核對模型，才能升格為 FT 時間證據。

`protocol.json`在 source generation／routing 前固定 code、lock、環境、generator、profile、upstream與native patch hashes。逐階段elapsed立即寫入並fsync [journal](journal.jsonl)。最初calibration未加計時，其elapsed=null；[獨立核對](verification.json)另計calibration／lowering／clock時間，不倒填原批次。[summary](summary.json)及每候選native records分開報routing／scorer／front state／lowering／clock；本次clock約0.30–0.38ms只是兩次獨立觀察，不作獨占核心／同CPU方法收益。Routing外層計時另含structural-control hook記帳，不能和inner native wall重複相加。

本輪 **3 new native routes、0 physical compiles、0 physical phase／fault scans、0 MC／decode、0 new research shots，μ0**。8項新clock契約測試通過；完整suite首次397通過／18因缺舊raw失敗，補歷史bundle prerequisite並還原32個archives後，18項重跑全部通過，即415項最終均通過。第一次失敗、還原前的18項失敗重跑（0samples）、恢復後成功重跑皆保留；不是宣稱一次415-pass無失敗執行。既有 CI 原先缺還原步驟；本輪同步在 workflow 加入完整歷史 checkout 與 tests 前 `restore_results.py`，避免乾淨 checkout 再缺同一批 fixtures。軟體另549sampler calls／17,812個p0或確定性樣本／0stochastic noise，與研究帳分開，見 [environment recovery](environment_recovery.json)、[完整首次log](test_missing_raw.log)、[最終重跑log](test_retry_log.txt)及 [software accounting](software_missing_raw.json)。本輪不新增noise／DEM成本或pilot，counts／CI／noisy／DEM hashes=null。所有舊133runtime／archives、組員修改、已交簡報及showcase/clean不改。

## 重播

Python **3.12.16**與原 `requirements-lock.txt`，不要改舊3.12.14紀錄。完整研究分支還原下列固定ZIP後即可重播；calibration直接讀ZIP，不需重跑研究或將所有raw全部解壓：

```bash
.venv/bin/python results/native_graphstate_2026-12-07/restore_snapshot.py
.venv/bin/python results/native_time_2026-12-08/verify.py
```

重播先驗證 [SNAPSHOT](SNAPSHOT.json) 全部交付hashes，再重建原始CZ來源／完整macro DAG、核對39個舊 emitted records與新來源兩份完整native lowering／clock，0新route／compile／sampling。此reader為post-run新增；其自身隨Git／SNAPSHOT固定，不假裝是原生route前的程式。原 `run.py --replay` 是最初clock replay，另有 [log](replay_log.txt)。[source/](source/)保留原 generator／MIT、完整原／expanded QASM；program/input/native/plan/routes/trials/clock及其hash可追。`--run`是本輪事前凍結的執行流程，已存在protocol時會拒絕覆寫；新研究需另立新目錄與設計，不能刪freeze重跑或修改時間權重。

## 原文與已知方法重疊

| 固定版本／本輪讀取範圍 | 與本輪的關係／未確認部分 |
|---|---|
| [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，2025-04-28，§4.3；wisq97c12a5原碼 | 原生搜尋依criticality選一個slot的合法集合；本輪沿用，而非新寫搜尋。HTML截斷於前半，使用38頁PDF讀取routing章節。原版hash與patch／函式AST實際核對 |
| [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)，2026-04-16，II-B／III-C／Algorithm2 | 已有方向／位置與操作時間感知的loose scheduling；本clock gate不是此方法重現。本輪未新查核或執行其artifact，效能不可混比 |
| [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)，2026-04-06，§2.4／§3.5.4 | 已有lookahead與minimum-height取捨；最早完成時間／DAG lower bound是已知方法，不是新意。本輪未重新執行其原方法control，舊control與未完成公平比較均保留 |
| [Litinski1808.02892v3](https://arxiv.org/abs/1808.02892v3)，2019-02-03 | 版本／摘要本輪核對；HTML、PDF與ar5iv工具重取失敗，不稱重讀完整方法。先前rules／AppendixA的閱讀紀錄保留；不把其τ約d cycles直接轉成本次TICK或ns |

這是可執行的 native-clock介面與必要實驗停止門檻，不是新的protocol／scheduler首創。既有其他方法重疊及artifact缺口見[文獻ledger](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)。

下一步：先找**確實有資源衝突、迫使ready集合取捨**的完整公開新家族，或補必要gate／protocol支援，再凍結同資源與搜尋／CPU預算、做完整physical資格。不要繼續 graph-state size／seed／權重掃描；也不回到hs4或LPN已達下界／singleton的救結果實驗。
