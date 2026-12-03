# 移動後接回原生 DASCOT 的完整來源操作

日期：2026-12-04（Asia/Taipei）。本輪接續[末端 I-transfer 資格](NATIVE_IDENTITY_MOVE_2026-12-03_ZH.md)，把移動從讀出前移到**兩個原生 CX fronts 之間**：q0 `(0,0)→(1,0)`，方向維持 0，後續原始 CX／H／全部讀出都在更新後的位置完成。這是原生位置狀態、實際 native paths 與完整 physical circuit 的銜接增量；移動時機事先固定，不是新的 movement selector。

## 沿用與新增

| 層次 | 本輪處理 |
|---|---|
| 普通邏輯來源 | QASMBench hs4，revision `357b942396d5c2b7cbc1c229c585a6ef5ccaebac`，SHA256 `f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63`；32 操作＝20 H＋4 X＋4 CX＋4 measurements，全 DAG／原始 classical output IDs 保留 |
| 原生 SCMR | wisq `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`，隔離 working copy。沿用既有 observer 15 行與 orientation/state 15 additions／2 deletions，小 patch 本輪沒有增加；總 diff 30 additions／2 deletions 可 review |
| 原搜尋 | 原 driver、enumeration／SA、criticality、Dijkstra、mapping 初始化與 path primitives；`unchanged_search` 核對其餘函式 AST 不變。One48／Two48 不介入，Author+Two 舊弱訊號不重試 |
| 新位置 adapter | [native_moving_front.py](../native_moving_front.py) 的 `MovingFront` 在 source CX8／9 已完成的固定 downset，加入一個有完整 backend graph 的 I-transfer，再把更新 mapping／方向交回原 router；後續 `initialize_to_remove` 排除新 live-data faces、釋放舊位置 |
| LS／physical backend | TQEC `50fa2210597632a79bd266b56a5fb8d9b00747bb`；沿用 cube／pipe、composition、correlation surfaces、compiler 與已資格化的 identity primitive。新增動態 XY 的 full-source lowering／worldline／時間帳，不把已知協議或 Pauli 傳播稱首創 |
| 執行入口 | [run_native_moving_front.py](../run_native_moving_front.py)，先凍結 protocol／程式／source／模型／seeds／停止規則，再 routing；選定 exact paths／graph 與五個完整 basis 另凍結，才開始編譯 |

初始 board 固定 11×11，data XY 為 `(0,0),(3,3),(6,6),(9,9)`，沒有 factories；全部可用空間不改，沒有 cap 或硬體以外的限制。原兩組 parallel CX 各兩個操作都保留，沒有 serial fallback。此次相容 bulk `ZXZ` 的 +X I-transfer 與先前末端 `XZZ` 的 +Y 不同；保留零額外 logical-H、每個 qubit 的 XX／ZZ identity generators、全部中間 cubes／pipes、spectator memory 與新舊位置的時空角色。

完整來源支援仍限 H／X／CX／terminal measurements／barrier。X 使用已驗證 Pauli frame，來源 logical H 仍為 20 條 H pipes，不冒充 identity rotation。T／feedback／其他 gate 不刪除或換 S，不新增「已支援完整應用」筆數；原 benchmark 支援／拒絕分母、全部凍結結果、未見家族隔離與 secondary research 停止門檻不變。hs4 已看過，五個 basis 只是一個 development 家族。

## 時間模型與資格

所有來源 predecessor、動態 data trajectory 與完整 data／ancilla reservations 都從實際組合 graph 及 emitted slices 取得。純 I-transfer 另外列為沒有 source ID 的 compiler event；它佔 3 block-z，不能當成免費移動、CNOT+free-move 或抽象 L-turn。`moving_timeline` 逐 pipe 檢查完整 lifetime，逐來源 H 核對**當時位置**的 X／Z walls 與 H pipe，拒絕來源依賴或 transfer overlap。

單位各自列欄：SCMR routing time steps、H layers、template blocks-z、Stim TICK、emitted moments、compile wall seconds。LS τ、QEC rounds、ns 以及 identity rotation 均 null；沒有一個 τ＝一個 QEC cycle 或固定 ns 的轉換。Physical-site catalogue 是此電路曾出現的 site union，不是 11×11 板的容量、峰值活躍數或可比較的硬體節省。

五個 cases 事前固定為原四輸出 Z basis 與四個 conjugate-X generator bases。每件保留四個 observables，驗證完整 source tableau／frame／phase、signed baseline detector/output flows、16 組 input signs、四個實際終端位置 probes；原 Z case 對回四個 source classical outputs。Stim signed baseline 每 call 的 false-accept bound 為 `2^-256`，probe 的 F2 傳播另列，不宣稱通用形式證明。

結構距離沿用固定 [fault support](../results/native_fault_distance_2026-12-03/fault_support.json)：全部 gate/preparation Paulis、two-qubit 全 15 種 Pauli、measurement report flips，以及每個 TICK／所有 declared sites 的 X/Y/Z。排除 weight1／2 的 detector-syndrome collisions，再獨立 forward replay 四個 observable 的 weight3 witnesses。證書只適用宣告 basis／局部故障集合，沒有 noise probability、DEM、decoder 或 Monte Carlo。

## 原文版本與重疊

2026-12-04 重新開啟並讀取下列原文相關段落；不把查無文獻當首創，也未宣稱完成這些方法的實驗重現。

| 原始來源 | 直接相關處／本輪界線 |
|---|---|
| [DASCOT arXiv:2311.18042v3](https://arxiv.org/html/2311.18042v3)，2025-04-28，§2.1；[wisq 固定 revision](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) | 已有有方向的控制／目標端口、互斥路徑與並行 SCMR time steps。本輪繼承這些原語，以 backend 支持的已知移動把位置 state 接到後續完整來源；不是發明方向約束或 lookahead |
| [O3LS arXiv:2604.15099v1](https://arxiv.org/html/2604.15099v1)，2026-04-16，§III-C／Alg.2、III-D | 已有動態調整 patches、在 frontier 的可行操作 reward、連通性檢查與 time-overhead tie-break；廣義 orientation／time-aware scheduling 已有先例。本輪無新 reward，也未重現其相同 artifact／公平資源實驗；共同候選／時間模型仍待建立 |
| [Litinski arXiv:1808.02892v3](https://arxiv.org/html/1808.02892v3)，2019-02-03，Fig.2c、Appendix A／Fig.40c | 已有 deformation 擴張／縮回實作 movement，clock 與 d code cycles 只粗略對應。本文用固定 TQEC emitted clock，不將自己 3 block-z 等同該文 τ／cycles |
| [Hamada 等 arXiv:2401.15829v6](https://arxiv.org/html/2401.15829v6)，2026-04-06，§3.3／Thm.1、§3.5.4–5 | 已有 3D paths／kink parity 與 lookahead；本輪沿用既有 first-turn odd-kink lift，原 router 選出的 XY 不替換。2D 路徑轉角不等於 data rotation，不引入每彎任意成本 |
| [TQEC 固定 revision](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb) | primitive／composition／physical compiler 屬原 backend；本輪實作的是 native live mapping、完整來源動態 placement、時空角色與資格串接，不是新 lattice-surgery protocol |

相關工作更完整矩陣及未確認 artifact 繼續保留於[11/30方向](POST_REPORT_DIRECTION_2026-11-30_ZH.md)與前次操作文件；SPARO／Synchronization／Demand-Driven Routing Space／CircLS／Patchwork／observable-aware 次要研究沒有被新名稱取代。尚未證明一個有別於既有方法且有效的 time-aware 策略。

## 實測與研究判定

| 量 | 原無移動完整來源（凍結基準） | 本輪中途移動完整來源 |
|---|---:|---:|
| source operations／原始 outputs | 32／4 | 32／4 |
| SCMR routing time steps | 2 | 2 |
| 每 front 的 parallel CX 數 | 2、2 | 2、2 |
| H layers／logical-H pipes | 7／20 | 7／20 |
| template blocks-z | 27 | 30 |
| Stim TICK／emitted moments | 636／637 | 699／700 |
| physical-site catalogue union | 618 | 587 |
| 完整 data lifetime（patch·moments） | 2548 | 2800 |
| protected idle（patch·moments） | 560 | 749 |
| LS τ／QEC rounds／ns | null／null／null | null／null／null |

五件皆為 699 TICK／四個 observables，每件枚舉 **1,436,863 個局部 fault channels**，全部 weight1／2 未偵測邏輯被排除，四輸出各有 weight3 witness，宣告 fault support 下距離為 3。原完整來源的無移動基準不刪；五個 basis 各自相對舊基準增加 63 TICK（protocol 層面的 W／T／L＝0／0／5，並非五個獨立 workload 的統計）。沒有 makespan 或 decoded-error 改善主張。

實際 I-transfer 為 block-z `[18,21]`、emitted moments `[413,476)`；原 source CX20／21 並行在 `[476,539)`，後續 H layers 在 `[539,609)` 與 `[609,679)`，四個原始讀出在 `[679,700)`，最末 physical data measurement moment 為 699。四個 data 都有完整位置 trajectory，並記錄每個 source gate 當時的 XY。

幾何診斷中，「contact bends」定義為 **含兩端 data 接觸邊的完整 Manhattan XY 路徑，連續移動 axis 改變的次數**。四條 CX 都是 2→2，沒有新增 L-turn 訊號；CX20 的 native ancilla path 從 `[11,12,13,14,25]` 變為 `[12,13,14,25]`，另外三條完全保留。Native front 仍為 2、order evaluations 6、gate-route calls 12；不把這些工作單位等同 CPU。Physical-site union 少 31 是這次 dynamic path／composition 的紀錄，**同板容量未縮小**，也沒有單獨凍結公平資源消融，故不報成硬體節省。

此來源兩個先後作用在同一 qubit 的 CX 形成至少兩個 CX slots 的 DAG 下界，原方法已排成兩個 fronts。固定本 H-first plan 與每 CX 3 block-z 的 backend 模型，單純縮短路徑不會縮短 CX stage；額外移動沒有抵銷成本的機制。**停止在 hs4 上調移動權重／L-turn／新 seeds 尋找時間收益。** 本輪採納可驗證的位置 state／後續 source gate 介面，並保留無移動為此例較好方案；下一個策略實驗需有真實競爭的完整來源與事前共同預算。

主研究呼叫合計 **2 native routes、5 次不同 ideal physical compilations、5 full-phase qualifications、5 structural scans**。第一次 run 漏接 `QUBIT_COORDS` 而在 timeline reconstruction 停止，沒有進 phase／distance；125 份原 runtime、完整 journal／failure 與第一份 circuit 均封存。v2 只修時間帳並補回歸測試，核對 graph hashes／paths／circuits 相同，重用兩份 route 和一份 compile，完成其餘四個 compiles／五份資格；沒有換 seed、板界、path、basis 或 fault support。

計時全部立即寫入並 fsync journal，再寫 artifacts。原 default routing 0.001509 秒（scorer 0.000003294 秒）；moving routing 0.477815 秒，其中 full-front state／primitive qualification 0.477015 秒、scorer 0.000003136 秒。新 controller 有實際驗證成本，沒有把它移出 routing 隱藏。Continuation 的 native lowering 0.422880 秒，graph lowering、timeline、phase 與 structural scans 各自列於 [timing](../results/native_moving_front_2026-12-04/timing.json)；首次完整 compile 17.828149 秒，後四次 18.498683／19.111419／19.150805／18.831210 秒，全部純 compile 計時都有保存。Reuse 的 compile 秒數填 null 並指向原紀錄，不能當 0 成本。

新 runtime 為 **Python3.12.16**（本環境可用版本），59 個 `==` 依賴及 TQEC commit 仍完全依 lock；沒有改寫舊 Python3.12.14 protocol 或舊計時。這是固定參數的 implementation qualification，並未凍結同 CPU／同候選 pool 的優劣試驗，不能用版本差異或 native evaluation units 做公平 CPU 結論。Calibration／Monte Carlo／decode 秒數為 0；研究 noise／decoder／counts／CI／noisy hash／DEM hash 均 null，μ=0，**0 new research shots**。既有軟體回歸的 p=0／deterministic fixtures 另記呼叫帳，與研究取樣分開。

下一步先尋找同完整 backend 支援且 native frontier 確有競爭排程的公開來源，保留未移動、無 cap 及全部較好並行候選，固定來源家族 development／held-out 與搜尋／CPU 停止規則；同 pool 的 score 消融另列。若現支援域找不到可抵銷操作成本的來源，應補有實作依據的操作／完整 T／feedback 支援，而非用任意時間常數救訊號。Identity rotation、一般多次 movement、magic-state／校正／供應模型仍待完成。Secondary DEM／等待成本研究維持封存，不加 noisy pilot，不製作簡報或 Appendix。

發布前 **328 tests passed（275.86秒）**；五份獨立compile-free replay全部通過（239.400秒），增加五個phase calls及五次structural scans，全輪含重播合計10／10。軟體suite原有fixture sampler另帳：549次calls、17,812份p=0／確定性probe樣本、0 stochastic-noise test shots；不是新增研究sampling／noisy pilot。27份archives／3681檔還原一致，原122份frozen runtime hashes與25舊archives保留。見[驗證帳](../results/native_moving_front_2026-12-04/verification.json)及[重播與完整raw入口](../results/native_moving_front_2026-12-04/README_ZH.md)。
