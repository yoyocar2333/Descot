# 同學XZ-aware新版：值得局部對接，先維持模型與backend的界線

> **同日補件更新：**四份QASM及`recycle/pure2_missing4.json`已在dev分支eed8107補交，缺件阻擋已解除；XZ55d85e4程式＋補件的隔離副本可逐byte重建14例原報表。新增8個模型重播全完成，6組表列metrics吻合，Compact的QFT122對119／adder43對44差異保留。見[補件核對與更新判定](PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md)。下文是55d85e4單一快照的原始審查紀錄，原凍結source／raw不改寫。

固定同學分支 `exp/xz-aware-tactical` 的 [55d85e4](https://github.com/yoyocar2333/Descot/tree/55d85e4385d5ebb3f6f455d96f97e97910079192/clean)，對照原 `dev/plan1202` [6e311db](https://github.com/yoyocar2333/Descot/commit/6e311db5b41d98be59c12f4528af4f98a4e22f75)；研究主線起點 [b514361](https://github.com/yoyocar2333/Descot/commit/b514361a1f578c647364642e628934ef8e384ab4)。本輪在獨立detached worktree檢查，沒有修改同學分支或其結果，也未聯絡任何人。

**判定：值得局部對接。新版端口方向約束與位置／方向state是真正的程式進展；現有十來源、兩種架構的20份表列模型指標全部重現。優先採納事件／候選／state介面，讓它接主線完整IR與合格backend；暫不整支合併，也不採納「已改善完整容錯電路38.8%」或「物理上不可超越MiniFlash」的說法。** 這保留同學已做出的成果，且避免花時間同步兩套尚未共用語意與時間模型的完整系統。

## 相對前版的實質進展

| 項目 | 舊版6e311db | 新版55d85e4與本輪判定 |
|---|---|---|
| 真實路徑端口 | 起終方向未受req_basis約束 | `allowed_dirs`／A* `start_dirs`、`goal_entry_dirs`已接入；30份重播的所有CX/T端點方向診斷無違規，這項舊缺口已補 |
| 方向state | 主要是gate的H-flipped req_basis | 明確 `orient[q]`、rotation完成時翻轉、`busy_until`及idle pre-alignment；值得沿用其state／event表示，但physical footprint／語意仍待qualified protocol |
| 位置與通道 | 舊雙排配置與搬移原型 | 加入2×2 islands、DAG-aware initial mapping、通道／停車role、compact與w_center=3配置；可作架構／擁塞development原型 |
| 搜尋 | 舊lookahead／move組合 | 明確下一front試排、候選篩選、A*早停消融及新trace；多個設計因素已有分組數據 |
| 完整來源 | parser會略過unsupported gate／measure | `preprocessor.py`逐byte未改，這項仍未補；以前提出的input guard仍適用，不能只因scheduler新版就跳過 |

雙向暴露是幾何鄰格條件，並不自動證明每個所需joint measurement／搬移落點都已有surface-code協議；本輪端口診斷亦僅驗證模型條件，不取代完整coded-circuit資格。

## 獨立重播的實證

Python **3.12.16**，僅標準函式庫、無外部依賴；凍結[source／script／config protocol](../reviews/xz_tactical_2026-12-03/protocol.json)後，對目前提交中存在的十份QASM各執行三種設定一次，共**30次模型scheduler calls**，另有4次較早的cat小型探索呼叫分帳。完整raw／source snapshot及hashes都保存；沒有重跑原生DASCOT、MiniFlash或physical compiler。

Compact／Throughput參數由handover文字與code推定：`mode=move_plus_freemove`，分別使用`compact_quad,center_width=1`與`quad_island,center_width=3`，flags維持default。這個推定對20份全部表列metrics成立，但缺少原ablation runner的完整參數manifest仍應補交。沒有為了符合表格改flag或重試seed。

| 現有來源 | Compact：重播／表列ticks | Throughput：重播／表列ticks | 目前Pure2，同compact配置，重播ticks |
|---|---:|---:|---:|
| spec36 | 22／22 | 21／21 | 22 |
| bell_n4（parser縮減後） | 4／4 | 4／4 | 9 |
| cat_state_n4（省略讀出） | 3／3 | 3／3 | 5 |
| hs4_n4（省略讀出） | 2／2 | 2／2 | 2 |
| qec_en_n5（省略讀出） | 11／11 | 11／11 | 11 |
| t_factory_bottleneck_n8 | 21／21 | 19／19 | 21 |
| parallel_t_n8 | 18／18 | 18／18 | **未完成：414為停止上限** |
| dense_cx_n12 | 17／17 | 12／12 | 16 |
| mixed_dense_n16 | 17／17 | 16／16 | **未完成：510為停止上限** |
| dense_cx_n24 | 14／14 | 12／12 | 16 |

前兩組不只ticks相同：grid、tiles、rotations、free/pure moves與volume等所有共同表列欄位皆吻合；全部parsed CX/T IDs恰好完成一次、原parsed-DAG dependencies通過。這支持**模型原型可重現**，不是否定其工程成果。四份量測來源仍沒有保留完整語意，故不能將這些記為完整FT benchmark完成。

額外的目前Pure2控制是為檢查同geometry下completion契約，不冒充原作者DASCOT、原報告Pure2或同CPU方法比較。它雖名為Pure2，仍可執行pure-move escape；不能解讀為嚴格no-move消融。

## 正式採納前的三個阻擋

### 1. 完整來源及協議仍不共用

`parse_qasm_file`的 `continue`仍省略量測／barrier及未知gate；沒有classical DAG／原始輸出校正。隨附bell有37條來源指令，只留下10條，省略23個RX／RY／RZ／U3及4個量測；hs4為32→28、cat8→4、qec30→25。H／S只記為0-tick audit，沒有完整Clifford frame與末端output qualification。主線完整hs4的32ops／原輸出驗證不能由這裡的「只排4CX、2模型ticks」替代。

Rotation仍只以 `path=[positions[q]]`記單一cell、時間直接設3；pure move可能只存起終點，free move是更改座標。缺少完整tree edges／intermediate footprints、XX／ZZ測量順序、ancilla state、byproducts與classical結果依賴。T/Tdg的factory tile可逐tick重用，尚未有distillation／產率／buffer／校正的backend契約。雙logical-qubit parity的body數與physical stabilizer weight也須分開，不能從2-body route標籤推得所有physical checks的weight≤2。

因此採納的是「移動會改變後繼可達性」與候選生成能力；其 `0-tick Free Move`／`3-tick rotation`仍屬待qualification的模型設定，不直接放入正式FT時間profile。主線已完成的是受限末端pure-I transfer，也不能反過來當作CX+free-move的證明。

### 2. 原比較表混合舊基準、不同資源與不完整artifact

`FINAL_4WAY_COMPARISON`的Pure2來自`results_summary.json`舊資料加`recycle/pure2_missing4.json`；後者**未提交**。14份表列來源中另缺四份QASM：`qft_n16`、`ghz_n20`、`adder_n28_clifford_t`、`random_clifford_t_n32`。沒有重建猜測來源來冒充重現。原report builder在乾淨checkout缺這個input；`run_experiments.py`亦列到缺失的adder QASM。MiniFlash本次執行的source／revision／flags未形成完整可追溯manifest，故未重跑或宣稱它已比較。

表列Throughput相對Pure2的38.8033%平均減少，**算術成立**，但14／14的tiles皆不同。例：adder為Pure2的100tiles對Throughput143tiles；hs4為16對40。這可作架構／搜尋共同改動的development觀察，不能回答目前「固定layout／資源／編譯budget」的主問題。單一報表內routing wall times亦沒有統一CPU或mapping／scorer／path分段，2.2×～3.3×的headline先不採納為公平速度結論。

### 3. 達到停止上限仍回傳貌似有效的ScheduleResult

目前while條件有 `tick < 6*len(routable_ops)+30`，退出後直接回傳，沒有complete flag或拒絕。實際Pure2同compact控制：

- parallel_t_n8：**64個parsed operations只完成45個**，仍回傳414ticks及volume17388。
- mixed_dense_n16：**80個只完成77個**，仍回傳510ticks及volume32130。

兩例的完整missing IDs／snapshots在raw。這是新控制的確定反例，**不聲稱它們等於原報告Pure2資料的失敗原因**。原報告cat Pure2的48ticks也恰等其stop cap且未附事件／completion證據；新code的cat同compact為5ticks完成，原48的產生設定不能核實，不能單憑cap相等斷言原始run完成或未完成。

本輪新增獨立 `complete_schedule`／`require_complete`，檢查parsed IDs exactly-once、missing／unexpected／duplicates與完整dependency時間，再允許把ticks當成完成品質。**5項測試通過**，涵蓋上述兩份真實capped returns的拒絕。這是可立即採納的資料守門；它仍不能補回parser刪除的source gates。未完成者保留為failure，不丟掉分母、不以cap當makespan或用巨額cap製造收益。

## 文獻與「理論下界」的界線

重新核對[Herzog2512.04169v1](https://arxiv.org/html/2512.04169v1) §3.1／4.1：CNOT+teleportation及lookahead已有先例，surface-code落點仍受X/Z牆限制；四連通與data端點合法不足以替代這些protocol條件。[O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)的方向／rotation／movement與layout取捨也已有先例。

[MiniFlash2610.30747v1](https://arxiv.org/html/2610.30747v1) §3.1與Appendix E區分逐CX/T execution及PBC extension，後者也研究merge容量限制；§4計movement。不能將整個方法一概說成「無限制多體PBC＋T-hoisting」，也不能把某個heuristic的107steps／40steps當物理上不可超越的下界。本輪沒有核實peer實際使用哪個MiniFlash版本／mode，因此只更正可支持的解讀，不冒充重現其artifact。

## 最小且有用的後續對接

**分工建議：同學保留candidate generation／layout prototype；主線負責完整source IR、protocol eligibility、合法性及實際事件時間驗證。** 接口先只傳資料，避免兩套scheduler互相改來改去：

1. 固定source revision／hash、完整operation IDs、outputs／classical predecessors及實際source coverage。
2. 固定board／initial placement／orientation、backend resource與time-profile hashes。
3. 候選事件輸出before／after state、完整path／tree edges與中間footprints、measurement／frame依賴；成本由已qualified backend回填，未支持操作保留拒絕。
4. 每次run輸出`completed／missing_ids／stop_reason`與stage wall／CPU／候選／path呼叫計數；明確區分model tick、SCMR、τ、QEC、Stim TICK。

完成一個「完整來源→CX+move protocol→下一個真實gate→原始輸出」閉環，再在共同layout／pool／CPU預算驗證，才考慮將策略接原生DASCOT；原Author／Author+Two／One48／Two48與更好並行／uncapped候選保留。`get_2step_need_mask`目前仍從鏈頭掃未完成nodes，非宣稱的O(1)且不只看兩個ops；如後續profile顯示熱點，再用cursor／suffix masks快取，不先擴大參數掃描救表格。

本次交付為**30個模型重播＋4個探索呼叫、5項guard測試、0次native DASCOT routing、0 physical compilations、0 new shots，μ=0**。主研究所有root runtime／固定依賴、凍結結果與舊簡報不變；前次320測試屬b514361，本輪沒有重建其3.12.14 physical環境或冒充重跑。所有已看資料維持development；不開held-out或secondary noisy／DEM線。

[凍結protocol／source／30份raw／重播命令](../reviews/xz_tactical_2026-12-03/README_ZH.md)。
