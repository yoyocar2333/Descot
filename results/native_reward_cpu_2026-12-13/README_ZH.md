# 原生 reward 的完整 Simon 對照與 CPU 上限

本輪新增**可執行的 CPU 預算契約及完整公開來源的原生控制組**。沿用原 DASCOT 的兩個既有 reward：`criticality`（remaining-chain權重總和）與 `gates_routed`（當步完成的gate數）；不改mapping、enumeration／SA、RNG政策、path primitive、助教profile或source。

| 同一完整Simon／固定資源，各3次串行計時 | TA time step | compile wall median s | compile CPU median s |
|---|---:|---:|---:|
| 原生 criticality | **138** | **0.028972040** | 0.028711976 |
| 原生 gates_routed | **142** | **0.028188553** | 0.025385946 |

兩者皆有**相同1 CPU-second接受上限**，全部六次未觸限。這是相同budget ceiling，不是相同CPU實耗；n=3是同一source的重複計時，**只有1個完整來源配對**。該配對gate-count為0勝／0平／1負，完整模型時間比原criticality多4步。這保留並實證原criticality的價值，**不稱本組改善原DASCOT**，也不把模型時間當已資格化的physical T執行時間。

## 沿用與新增的程式

| 部分 | 本輪實作／界線 |
|---|---|
| 原生 DASCOT | 固定wisq97c12a5；原`best_realizable_set_found`、`criticality_fast`、`gates_routed`、enumeration／SA／R1 tie規則及Dijkstra不改。直接傳原`reward_name`，不是自製近似控制 |
| 現有TA backend | 凍結`ta_cost/`、原trace＋TA patch、完整CCX frontend原bytes沿用；[隔離working-copy diff](native.diff)可review，不疊舊port-state patch |
| 新CPU契約 | [cpu_budget.py](cpu_budget.py)：POSIX ITIMER_PROF／SIGPROF、route／order／front／Commit的process-time checkpoints、結束前CPU接受檢查。超時／不完整只保存stopped raw，沒有makespan fallback |
| 新比較wrapper | [run.py](run.py)：兩個literal native reward、相同budget、完整pool、三次交錯順序與分階段計時；不新增候選、lookahead、L-turn、動作或硬資源cap |
| 最新只讀reader | [reader_v2/verify.py](reader_v2/verify.py)驗證完整56事件、source／macro／六輸出、CPU、192個保存candidate launch與兩份完整event-DAG；不呼叫route/search |
| 事後機制診斷 | [reader_v2/mechanism.py](reader_v2/mechanism.py)只從固定raw計算等待／資源／幾何，不是decision前score或新的實驗 |

Root `verify.py`是事前凍結但有JSON鍵排序缺陷的舊reader，為保持protocol hash留存，**重播請用reader_v2入口**。Reader修正未改compiler、profile、來源、預算或六個已完成結果；[來源與修正provenance](reader_v2/PROVENANCE.json)可追溯。

## 取樣前設計與公平範圍

[protocol.json](protocol.json)／[freeze.json](freeze.json)在本批執行前固定source／program／layout／資源／seed1／CPU1s／三次交錯順序／停止規則／程式hash。Mapping直接重用先前凍結結果，**0新mapping**。仍是完整Simon原24操作→56事件、2CCX的全部14T/T†、6wires（含q5spectator）／6原量測與classical destinations；[原macro證據](../ta_ccx_2026-12-13/README_ZH.md)未改。

資源仍為原6-wire SquareSparse9×9、6live data、16個模型中的cold magic準備sites；原mapping／全部中間footprint／lifetime／protected idle與理想magic／correction-frame假設保留。沒有硬體cap、free magic、移除原並行候選或已知較好方案。先前**無CPU上限的138步完整native reference**保留於原目錄，本輪三份criticality timeline的原始bytes皆完全相同；舊0.025684197s沒有重貼當新計時。

兩種reward採相同原生參數（temperature10／cooling.1／termination.1／order_fraction1／原seed1與每remaining-state RNG重置／wall timeout300s），model最大10000步。三次順序依事前規則為R1→count、count→R1、R1→count，沒有根據結果換seed或調tie-break。每個完整compile計CPU的範圍包含重新frontend／macro lowering、clock初始化、driver、pool觀察、event lowering及ledger；imports／setup／mapping／結果磁碟寫入／controls／獨立資格驗證另外列帳，沒有藏入scorer或以evaluation units冒充CPU。Frozen protocol中的I/O排除指結果artifact寫出；frontend的source讀取與pool hash的in-memory序列化實際包含在budget內，按程式範圍如實計時。

CPU timer會計process的user＋system CPU；C函式內signal可能延後交付。因此本契約用**結束前process_time≤1s**作完整結果的必要條件；超過即拒絕，不宣稱所有被中止程序都能零overshoot於1s停止。SIGPROF與現有native wall SIGALRM分開；已有profiling timer或被blocked的SIGPROF會拒絕覆蓋。測試覆蓋真CPU busy-loop中止、延遲signal的final拒絕與callbacks／handler還原。

六次TA完整編譯各44實際orders／252path calls（含168model probes）；數量這次相同，並非CPU相等的證明。共同前綴含首個分歧共22個state，**所有raw trials／local pools完全一致**。time127後state與候選池可分歧，所以不是相同全域pool。原生內建gate-count對照不取代One48／Two48、Author＋Two、Hamada等原定方法；這些門檻仍保留。

## 原criticality為何少4步

共同state的time127，原生實際嘗試的三個候選都只能啟動1個T類gate：

| 原生候選routed ID／完整source ID／qubit | 原R1 | gate-count | 當下native path長度 |
|---|---:|---:|---:|
| 23／36／q3 T | 1 | 1 | 3 |
| 25／39／q0 T | 2 | 1 | 9 |
| 26／40／q1 T† | 2 | 1 | 7 |

`criticality`依原先first strict maximum選q0；`gates_routed`三者皆1，依原順序保留第一個q3。沒有為了結果重寫tie-break，沒有排除較好的原候選。R1的2與1是原remaining routed-chain權重，不是時間或機率。

| 完整後果 | criticality | gates_routed |
|---|---:|---:|
| q3 source36的T結束 | 132 | 130 |
| q0 source39 launch（含transport起點） | 127 | 129 |
| q0 source39 path長度 | 9 | 11 |
| q0 source39 primitive T時段 | [135,136) | [139,140) |
| 最後source41 CX時段 | [136,138) | [140,142) |
| 全部原輸出完成 | 138 | 142 |

較早完成q3的局部選擇，伴隨關鍵q0晚啟動2步、其後transport增加2步，完整policy最後晚4步。這是兩個完整policy／同共同前綴的觀察，**不是另外做過只改單一決策的counterfactual試驗**。所有後續actual paths／供應／租用事件均保存，不能以「當下path短」宣布完整時間更好。

| 幾何／等待／資源 | criticality | gates_routed |
|---|---:|---:|
| Magic Move | 44 | 46 |
| Data-patch-steps | 828 | 852 |
| Protected idle patch-steps | 714 | 736 |
| 逐時完整allocated聯集tile-steps | 3408 | 3534 |
| Lease tile-steps（含重疊） | 640 | 680 |
| CNOT contact bends | 42 | 42 |
| Magic-path contact bends | 32 | 32 |

兩者皆14次準備／相同14CX、14T/T†、10源H、無data Move／Rotate新增動作。Bends包含data端點接觸，是幾何診斷，不等於data-patch rotation；此配對的bend總數相同，**沒有支持額外L-turn reward的排序訊號**，不為每彎任加時間。

重用已資格化的12/11事後event-DAG工具，完整policy分別精確重建138／142，所有actor starts無未解釋gaps。Source spans62／64、magiclinks66／68，observed-demand edges才重建完整138／142；這仍是固定plan／已觀察供應政策證書，不是全域最優界或pre-search預測器。

## 時間、完整語義與執行帳

[clock_domains.json](clock_domains.json)逐欄記錄來源／program／profile／code／plan hashes、兩種CPU與wall median、22 SCMR projection slots、24 TA native launch fronts、138／142 TA steps、10源H事件。Physical H layers、block-z、LS τ、QEC rounds、Stim TICK／ns轉換與physical ideal hash均null；不把TA步當QEC cycle或固定ns。

| 編譯wall s（3次median，nested不可全加） | criticality | gates_routed |
|---|---:|---:|
| 完整compile | 0.028972040 | 0.028188553 |
| Frontend | 0.005631778 | 0.005436885 |
| Driver（含model／scorer／observer） | 0.023007022 | 0.022631197 |
| Model lowering（driver內） | 0.012390117 | 0.012538651 |
| Scorer（driver內） | 0.000014433 | 0.000010022 |
| Pool observer（driver內） | 0.005122345 | 0.004748158 |

CPU ranges分別0.025128022–0.031181002與0.024539797–0.029879494s；wall ranges分別0.028298698–0.035510551與0.027808070–0.030177644s。完整每次records保留，shared host／warm imports／n=3，沒有獨占CPU或compile speedup推論，亦未做CPU-budget quality curve。

六份完整56-event schedule都重新驗證原24-operation任意輸入64×64operator與全部64個六位元POVM effects，最大誤差分別2.498e-16／1.249e-16；source／macro／六條lifetime／classical outputs／resource legality均通過。這是logical與TA model完整性，不是encoded T／CCX、fault distance或decoded any-error資格。

本輪研究總帳：**10次native routes＝v1停止於control核對的2次＋有效設計的2個controls／6次TA完整compile**；0新mapping、0physical compile、0 MC／decode／DEM、**0 new shots，μ=0**。每次reader重播192份保存候選作legality檢查，沒有生成新path，不把它們當192個applications。全部noise／decoder／shots counts／CI／physical ideal／noisy／DEM hashes null。

兩個實作修復完整保存，沒有因結果不理想重跑：

- [stopped_v1/](stopped_v1/)保存首次protocol／程式與兩份unit controls。JSON list與記憶體tuple直接比較造成誤判；serialized paths／hash／RNG／counts其實全一致。修正正規化後以相同source／資源／seed／CPU上限及新隔離worktree執行；v1沒有TA比較結果。
- [reader_v1_failure.json](reader_v1_failure.json)記錄六份結果完成後的reader缺陷：JSON讀回後factory整數鍵變成字串，再canonical排序無法與原bytes比較。最新reader直接比較原始bytes；**沒有重跑六次比較**。原compiler／protocol與frozen reader仍在，最新入口為reader_v2。

**493項完整tests一次通過（286.94s），含10個新CPU／literal-reward contracts**；最新reader與posthoc機制reader均通過。三份native timeline逐byte精確重現舊無CPU cap基準，並未修改或重計舊結果。

## 文獻、門檻與重播

這輪原生控制源自固定[wisq97c12a5 sarouting.py](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py)的`name_to_func`、兩個reward及原strict-maximum更新；非我們提出的新方法。DASCOT [2311.18042v3，2025-04-28](https://arxiv.org/html/2311.18042v3)、O3LS [2604.15099v1，2026-04-16](https://arxiv.org/html/2604.15099v1)、Litinski [1808.02892v3，2019-02-03](https://arxiv.org/html/1808.02892v3)、Hamada [2401.15829v6，2026-04-06](https://arxiv.org/html/2401.15829v6)的既有方法重疊／artifact未完成處沿用[文獻門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)；lookahead／orientation／等待與標準CCX不當創新。

CPU語義依Python3.12.16官方[signal.ITIMER_PROF](https://docs.python.org/3.12/library/signal.html#signal.ITIMER_PROF)與[time.process_time](https://docs.python.org/3.12/library/time.html#time.process_time)；延遲signal的final拒絕是本輪可測實作契約，不是「執行絕不overshoot」的推論。

[舊Author＋Two結果](../author_native_two_2026-11-28/README_ZH.md)與全部弱訊號保留，沒有新seed救結果。其原`FrontReward`只按executed IDs cache，假設path於下front釋放；多步TA transport／cold inventory／pending leases需要正確state adapter後才能比較，不能直接套舊SCMR callback就稱完整同支援域控制。One48／Two48是不同候選搜尋控制，本輪兩個native reward不混稱它們。必要完整原方法／相同CPU消耗的預算效益評估仍未全通過。

```bash
.venv/bin/python results/native_reward_cpu_2026-12-13/reader_v2/verify.py
.venv/bin/python results/native_reward_cpu_2026-12-13/reader_v2/mechanism.py
.venv/bin/python -m pytest -q tests/test_native_cpu_reward.py
```

全部既有345項snapshot bytes保留。完整TA source覆蓋仍3／7，原native physical3／10與terminal-Pauli extension1／10分開，physical T不升格；已見Simon只作development，held-out sealed。下一步保留此native baseline及CPU契約，先補必要原方法的完整資源state adapter／預算對照或physical T協議；不以local短path、L-turn、weights、seed或layout重啟已停止的selector。沒有修改已交簡報、同學分支或次要研究停止判定。
