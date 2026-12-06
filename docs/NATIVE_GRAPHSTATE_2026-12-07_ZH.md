# 完整公開 graph-state：原生候選、CZ／隨機讀出支援與資源取捨

日期：2026-12-07（Asia/Taipei）。依11/30報告後主線，本輪把一份完整 MQT Bench graph-state 接到原生 DASCOT 與完整編碼時間軸。**13 個原始操作全保留，三個事前固定控制得到兩份不同且已資格化的完整幾何**；不再增加 hs4 動作變體或 LPN singleton 調參。

採納完整 CZ／rank0 隨機輸出介面與可重播候選池。Native 降冪控制的總 ancilla 路徑面數 **60→44（−26.67%）**，較短的幾何保留為資源參考；兩個新控制相對 Author 的完整 quantum emitted makespan 都平手。本輪沒有時間收益或新演算法首創的主張。

## 完整來源與原碼改動

公開生成器：[MQT Bench graphstate.py](https://github.com/munich-quantum-toolkit/bench/blob/b57dd56fad0eb121f3acb94b57c682255b49fe5e/src/mqt/bench/benchmarks/graphstate.py)，revision `b57dd56fad0eb121f3acb94b57c682255b49fe5e`、Git blob `9af5b82ce79a99fe75b70c790830f52dc87fda34`。固定 `num_qubits=4,degree=2,seed=1`，在任何生成／routing／physical 結果前保存 [admission freeze](../results/native_graphstate_2026-12-07/admission_freeze.json)。這是公開 generator 的完整固定特化，不是從其他應用抽出的 kernel。只略去 registry import／decorator，函式本體 AST hash固定；MIT license與未修改generator都在 [source manifest](../benchmarks/public_2026-12-07/manifest.json)。NetworkX3.7／Qiskit2.5.2及其餘依賴固定。

| 表示層 | 實際內容 | 不能混稱的量 |
|---|---|---|
| 原始完整邏輯來源 | 4H＋4CZ＋1barrier＋4measurements，共13操作／4輸出 | 普通來源圖本身不是容錯QC |
| 明示 implementation DAG | 每CZ完整展開為 H(target),CX,H(target)，共12H＋4CX＋barrier＋4readouts＝21操作；不取消任何H | source CZ與實作CX IDs分開；保留每個macro predecessor edge |
| 原生 SCMR | 四個CX送入原driver／enumeration-SA／criticality／Dijkstra，三個slots，中間兩CX保持並行 | local H不占SCMR slot，不能宣稱零 physical 時間 |
| 編碼電路／事件圖 | 固定TQEC50fa221輸出理想Stim circuits，全部H牆型交換／中間ancilla／data lifetime／readout records保存 | LS τ／QEC rounds／ns均未驗證，保持null |

CZ恆等式用原始 CZ 矩陣與完整 expanded Stim tableau **獨立核對，包含global phase**。每個原始source ID連到全部implementation parts，原source的quantum／barrier／classical predecessors加在首個part前；每案 `original_events.json` 逐邊核對。四個原始量測與classical mapping完整保留。來源沒有T／feedback／magic-state，沒有為支援而刪除或替換它們；含T／Sdg／feedback來源的拒絕分母繼續保留。

wisq固定 `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`，隔離working copy套用原有observer／port-state兩個小patch；[實際diff](../results/native_graphstate_2026-12-07/native_worktree.diff)可review，本輪沒有新增wisq檔案改動。Default unit-time hs4 hash `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` 實際重現。Mapping是事前固定的對角位置 `(0,0),(3,3),(6,6),(9,9)`，沒有執行新的mapping optimizer；原native driver與path primitives沿用。

新 [native_graphstate.py](../native_graphstate.py) 提供完整來源展開、原source DAG／event ledger、rank0資格與native-order controls；[run_native_graphstate.py](../run_native_graphstate.py) 提供凍結／執行／重播。Author仍用原criticality選擇；升／降冪只是從作者**已實際試算過**的orders選出結構控制，不叫Author+Two／One48／Two48或新的time-aware scorer。原搜尋先完整執行，沒有新增path search或移除候選，hooks結束會恢復。

## 同一來源、資源與候選證據

三個控制共用完整source、mapping、11×11原生board、routing seed1及原native參數。中間ready2：唯一orders為 `[0,1]`／`[1,0]`，原程式含initial duplicate共試算3次；每完整route的front試算為1／3／1，共5 calls、8 gate-route calls。四個native CX的criticality為 `[3,2,2,1]`，三front的總reward為 `[3,4,1]`；中間兩個可全部路由的orders皆為2+2=4，因此可以出現幾何不同的平手。這是原native CX投影的dependency-depth查表，不是把source H或physical時間算入原R1。

| 控制 | SCMR slots | H layers | template block-z | Stim TICK | emitted moments |
|---|---:|---:|---:|---:|---:|
| author | 3 | 7 | 30 | 699 | 700 |
| native_order_ascending | 3 | 7 | 30 | 699 | 700 |
| native_order_descending | 3 | 7 | 30 | 699 | 700 |

| 控制 | 四CX ancilla面數總和 | contact bends總和 | physical site聯集 | data patch·moments | protected idle | 全gate ancilla face·moments reservation |
|---|---:|---:|---:|---:|---:|---:|
| author | 60 | 20 | 1204 | 2800 | 1372 | 3780 |
| native_order_ascending | 60 | 20 | 1204 | 2800 | 1372 | 3780 |
| native_order_descending | 44 | 20 | 942 | 2800 | 1372 | 2772 |

升冪與Author是exact duplicate，保留各自native raw／計時與alias，沒有當成第三個獨立physical幾何。降冪使中間 `CX(1,2)` 的ancilla面數21→5，`CX(0,3)`仍17；每個CX實際stage均63emitted moments。兩路的 `CX(0,3)` 長度同17、方向／端口相同，但contact bends4→8而stage仍63；全電路bend總和皆20。**此已資格化profile沒有每彎固定加時間的訊號，總L-turn成本亦無法區分這兩份幾何；不新增L-turn預設權重。**

![兩份完整原生幾何的中間並行front](../figures/native_graphstate_geometry_2026-12-07.svg)

所有data從0存活到700，完整等待分段保留。Ancilla硬合法性用每個gate完整中間XY footprint核對，原生路徑／兩臂graph／每層發射slices均在raw；上表face·moments是整個footprint保留整段CX stage的保守資源帳，與逐cube emitted-slice帳分開，沒有冒充最小實際硬體存活量。固定board是宣告的backend模型資源，不是真晶片cap；沒有加額外cap或刪原較好並行候選。全部basis／候選的共同physical-coordinate catalogue為 **1379 sites**，hash與完整座標隨 [analysis](../results/native_graphstate_2026-12-07/analysis.json) 保存；個別circuit的site聯集不等於晶片容量或peak硬體節省。

## 為什麼這份來源不再調縮時權重

完整21操作DAG、固定CZ三步分解及本backend emitted-duration下，H=70、CX=63、末端readout=21、barrier=0。保留的macro DAG有三個CZ的critical chain，因此一條critical path為 `70+3×(70+63+70)+21=700`。從實際事件獨立計算的三個lower bounds為 **700、700、700**，全部達到。這個下界只限定當前非抵銷分解／macro依賴／發射時鐘，不是任意lattice-surgery協議或device-return wall time的全域最優證明。

![完整來源的實際編碼事件時間軸](../figures/native_graphstate_timeline_2026-12-07.svg)

因此本輪採納完整公開source及resource geometry參考，**停止在此4q來源調seed／time-score／L-turn**。下一步先要求新完整來源在固定backend時間模型下確實有時間slack／不同合法makespan，或補必要gate／protocol支援，再投入更多全basis編譯。這是有證據的研究篩選，不把模型下界平手當成整個研究問題的否定。

## Rank0不等於沒有四個輸出

原始graph-state全Z量測有四個intrinsic random bits：16種 `[c0,c1,c2,c3]` 字串各1/16。因此原應用deterministic observable rank=0，不能為了TQEC方便就替換成單一parity。v1在convenience correlation finder拒絕空rank時，於任何physical compile前停止；[原停止紀錄與146檔capsule](../results/native_graphstate_stopped_v1_2026-12-07/README_ZH.md)保留2次已完成routes、9次graph lowering、0compile／phase／scan／shots。修正明確採用作者已有 `compile_block_graph(observables=[])`：先逐項證明原source所有非平凡Z characters皆非確定，再核對backend underlying ZX finder也回空清單；沒有catch其他錯誤或刪physical量測。原source／layout／native bytes與所有舊graph-state函式AST不變，兩個route records按hash exact reuse，新做另兩個控制，沒有seed rescue。

每份完整幾何都事前固定九組boundary circuits：八組覆蓋全部8個source X/Z generators，只有 `original_z` 保持原準備／讀出。其他八組是完整channel資格，不算八個應用。八組各保留rank1 correlation basis；source unitary／phase／input-final位置probes及局部fault-set distance3皆通過。Rank0原應用沒有distance/error observable，該欄填null，不把rank1 generator距離冒充四輸出decoded-any-error。

原應用全部四個final-data parity rows及classical records保存。兩個不同完整幾何各驗證16 signed-Z inputs×16joint characters＝256精確等式，再重建全部16個輸出機率。全Z分布對phase錯誤不敏感，故不單靠均勻分布證明unitary；另八個完整generator-boundary證明保留。Terminal record依賴皆可在moment700後取得，但terminal classical processing／device-return seconds未校準，均null。未定義或量測intrinsically random trajectories的完整decoded-any-error。

## 執行、測試、計時與可重現快照

[protocol](../results/native_graphstate_2026-12-07/protocol.json)／freeze固定程式、source、DAG分解、layout／resources、seed、全部basis／output characters、fault-support與停止規則；`candidate_freeze.json`在任何physical compile前固定全部27個候選×basis records的完整plan／paths／graph／flows。只對exact graph／basis／flows／frame／source／target相同者共享proof，每個alias仍有自己的完整timeline與source macro ledger。總共 **18新ideal compilations／18研究phase／16研究structural scans／2完整原應用distribution**，不是27次新physical compile。跨v1＋完成批總4次新native routes（default1＋完整source的三控制），2次exact reuse不重複計新執行。

**初次394項完整regression通過（302.27秒）**；另8個independent exact-replay adapter檢查通過（0.78秒）。分段封存後，移除本輪raw再跑完整suite：**407項通過**，包含5項分段重組／損毀／保留既有不同檔案測試，證明舊CI不依賴本輪raw。兩次suite與獨立重播的計時分帳。獨立重播完成27個records、18個互異signed-phase proofs、16次fault scans、2次full-distribution checks，0newroute／compile／shots；使用已知complete stabilizer flows／GF2精確消去核對相同signed predicates，沒有把legacy 2^-256 per-call checker標籤當作這次exact replay的實際呼叫。先前一份existing circuit的exact preflight另帳1次，2.8374秒，沒有重做routing／compile／scan。這是已知代數的獨立資格驗證，不是新decoder／scorer或novelty。

研究每階段純wall elapsed立即寫journal並fsync後才寫其他artifact，計時合計如下（秒）。舊default／Author routing原計時留在停止批及reuse sidecar，新run不補作新routing秒數；scorer／front-state在各native record另列。部分physical資格與software suite同時執行，單次wall計時不是exclusive-core／公平CPU比較，5 evaluation calls也不是等CPU證據。

| 階段 | 本完成批 elapsed秒數總和 |
|---|---:|
| native_lowering | 0.001156 |
| graph_lowering_freeze | 1.235497 |
| native_route | 0.005172 |
| graph_lowering | 1.340056 |
| physical_compile | 490.833178 |
| source_phase | 2644.959955 |
| basis_structural_scan | 71.070837 |
| full_timeline | 1.687826 |
| original_source_events | 0.002046 |
| full_original_distribution | 4.359987 |

Archive含 **1184份完整raw**，SHA-256 `e192bb035dcdf801f133a6f42eae23decacbc4a57c3c4031f3592f2854d0f26b`；[分段快照manifest](../results/native_graphstate_2026-12-07/archive_parts.json)／[重組工具](../results/native_graphstate_2026-12-07/restore_snapshot.py)／artifact hashes／source與plan／程式／profile／ideal hashes／runtime capsule皆可追溯。研究 **0 new shots、μ=0**；兩次軟體suite共1,098sample calls／35,624p0或確定性樣本／0stochastic-noise samples。Noise／decoder／counts／CI／noisy／DEM hashes=null，MC／decode未執行。舊131 frozen runtime與原31archive entries保留，held-out policy hash不變；組員分支／簡報／secondary DEM線未動。

## 家族、支援分母與原文版本

整個MQT graph-state generator家族（其他n／degree／seed也包括）固定development，不因這個來源剛加入就稱held-out；與reserved Qiskit `random_clifford_circuit` generator分開，但不宣稱此4q來源提供獨立跨家族效果證據。[family split](../benchmarks/POST_REPORT_FAMILY_SPLIT_2026-12-07_NATIVE.json) 保留舊reserved policy的hash、禁止取樣與未凍結評估狀態。必要原方法／公平CPU budgets、完整benchmark與T／feedback支援門檻仍保留。Active actual-native支援分母由舊8來源＋MQT graphstate變9：3份完整ideal/readout資格、4份frontend admitted；[分母表](../benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-07.json) 不改寫其他adapter／歷史來源的結果。Raw source中繼承的舊homogeneous-profile intake flags與SCMR zero-duration `model`只屬舊audit／原生投影，不能拿來替代本輪physical事件時間；scope sidecar另列。

| 原文／artifact精確版本 | 相關方法、重疊與未確認 |
|---|---|
| [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3) §4.3、Alg3；wisq97c12a5 | 原criticality／順序搜尋／Dijkstra沿用。本文的full-source backend與order controls不是重新發明dependency-aware routing，也未完成全篇benchmark重現 |
| [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1) III-C、Alg2 | 位置／方向與patch操作時間排程已有先例；本文未重現O3LS完整artifact或宣稱首創 |
| [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6) §3.5 | lookahead與3D路徑／kink已有先例；舊部分kernel controls不代表必要原方法公平比較完成 |
| [Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3) rules／AppendixA | 重讀patch操作與時間定義；文中step與d cycles只是粗略對應，不能套成本文Stim TICK或固定ns |
| [MQT Bench2204.13719v3](https://arxiv.org/abs/2204.13719v3)，Quantum7,1062(2023) | 原benchmark工具引用；精確generator pinned b57dd56，不冒充2023版本artifact。Abstract／版本及官方citation核對；本輪該paper HTML／PDF重取失敗，generator原碼完整讀取 |
| [Stim2103.02202v3](https://arxiv.org/abs/2103.02202v3)；[TQEC50fa221](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb) | 已知stabilizer／compiler工具；zero-observable API與完整flow algebra為資格adapter，不是新protocol／decoder。其餘近期方法未比較部分沿用既有literature ledger，不以未找到文獻當首創 |

下一輪先用來源DAG及已宣告的backend操作時鐘排除已達下界的縮時案例，再接真正有不同合法完整makespan的公開來源或必要gate-support；freeze來源家族、候選、resources與search／CPU預算後才做方法比較。保持本次resource較好候選及Author不刪，μ0，不重啟DEM／noisy pilot、不做PPT／Appendix、不聯絡任何人。

冷啟動／快照／重播見 [結果README](../results/native_graphstate_2026-12-07/README_ZH.md)。
