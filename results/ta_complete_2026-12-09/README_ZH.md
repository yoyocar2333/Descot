# 完整公開 S† 來源：原生 DASCOT 助教成本模型

[回結果總覽](../README.md) · [原碼導覽](../../docs/README.md) · [前一輪成本表與原碼 patch](../ta_cost_2026-12-09/README_ZH.md)

新增完整 `error_correctiond3_n5` 的 **S† 占位／時間整合與精確邏輯驗證**。兩個事前固定的原生 layout 均完成 **119／119 操作、5／5量測、96 time steps**，沒有刪 gate 或只取 CX kernel。既有 native driver、enumeration／SA、criticality、Dijkstra、TA patch／profile／event model 都逐 byte 沿用；新增的是[完整公開來源 wrapper、下界與邏輯檢查](run.py)，不另建 scheduler。

| 原生 layout | time step（TA 模型） | compile time（暖載入） |
|---|---:|---:|
| Compact，7×5 | **96** | **0.028715925 s** |
| SquareSparse，9×9 | **96** | **0.022461796 s** |

這是兩種不同面積資源的 model qualification，**不是固定硬體下的新方法勝負或編譯加速證據**。每個 layout 使用自己原先凍結的 mapping／factory sites，三個模式使用相同 layout；兩個研究 run 串行執行，之後才跑 software suite。`compile` 計時從 parsing 起至完整 event ledger 建構，排除 imports／安裝／git／兩次baseline／I/O／獨立驗證；原生routing、scorer與time-model／lowering另存 [Compact timing](compact/timing.json)／[SquareSparse timing](square_sparse/timing.json)。共同300s timeout是事前上限，不能當相同已消耗CPU。

## 為何做這個增量

前一輪 qec_en 含T，但成本表 S／S† 的1-step空Z鄰格條件只有小型契約測試。本來源補上**完整原定公開 benchmark**的S†支持，而非另增fixture或相容性稽核。完整保留49CX、62H、2S†、1identity、5measure；H0交換XZ、S†1占data與空Z鄰格、CX2占完整path、全部依賴及5data全生命週期，沿用助教模型。

Source固定為 [QASMBench357b942396d5c2b7cbc1c229c585a6ef5ccaebac](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/small/error_correctiond3_n5/error_correctiond3_n5.qasm)，SHA256 `c33b5a03491bceb26ca6d494632936614df035a352d437369eca28087ae72ff5`，Git blob `ca69255273ef890803a130d2464f40c7d8e8cd16`；沿用原[manifest／license](../../benchmarks/public_2026-11-02/manifest.json)，來源不改寫。所有這類已見來源都只是development；不是新的held-out家族。

## 實測、完整性與研究決策

| 檢查 | Compact | SquareSparse |
|---|---:|---:|
| 完整原source／原輸出 | 119／5 | 119／5 |
| 原碼／patch關閉控制對上舊hash、paths、counts、RNG | 通過 | 通過 |
| 原SCMR slots／新TA native launch fronts | 48／48 | 48／48 |
| TA makespan／同profile source-DAG下界 | 96／96 | 96／96 |
| 最大native並行CX | 2 | 2 |
| feasible集合有候選未選中的fronts | 0 | 0 |
| data patch·steps／protected idle | 480／282 | 480／282 |
| ancilla tile·steps（含S† helper） | 340 | 340 |
| 實際identity Rotate／data Move／magic準備 | 0／0／0 | 0／0／0 |
| 完整Clifford signed generators | 10／10 | 10／10 |
| 全部5位元原joint輸出機率精確核對 | 32／32 | 32／32 |

所有48個CX都經q2，另外一個CX(0,1)與CX(4,2)保留原生並行，故98總CX·steps能在96內完成。兩個S†各需1step，但可在其他qubit的CX期間執行，沒有把它們無條件加到總時間。5個data仍從0至96完整保護；未因量測已ready就刪掉後續存活期。固定factory sites（Compact10／SquareSparse16）原封保留，這個無T來源不啟動magic準備，也不釋出factory當額外routing空間。

精確邏輯檢查把完整原source與**按實際事件時間重建的logical Clifford circuit**比較，全部10個X／Z generators連符號一致，涵蓋任意輸入的Clifford channel，不只|0⟩單一輸入。依原c0..c4映射，以32個Z-joint characters的Walsh反演算出全部32個機率：偶數parity的16字串各1/16，其餘為0。這是原應用理想隨機輸出分布，不把隨機結果當error，也不把單一parity當完整decoded-circuit表現。原／重建logical Stim hashes、完整表及每個measurement的clbit／時間在各 [analysis](compact/analysis.json)／[analysis](square_sparse/analysis.json) 中；**physical ideal／noisy／DEM hashes仍null**。

**依run前規則停止此來源的seed／權重／L-turn／selector調整。** 兩案已達此固定source分解／TA成本的96-step DAG下界，所有原生feasible集合都完整選入，沒有可供新scorer改善的取捨。這個下界不是任意LS protocol的全域最優。採納的是完整S† source支援與下界判斷，不把持平包裝成時間收益。

## 可追溯設計與門檻

[admission](admission.json)／[admission freeze](admission_freeze.json)及兩個case的protocol／freeze，都在第一個研究routing之前固定：原source／兩個layout與mapping、native97c12a5、全部程式／profile／patch hashes、seed1、每模式一次、native300s／model10000step上限、六次總route與停止條件。兩個baseline各重現舊完整schedule hash：Compact `83258390710bed4720554eda3b46875975121d78a04cd530667f4abf9cbcebba`，SquareSparse `d0d4beb136a7accd3cdb91f581828fa2238c45ec9ae6ef6350353f97b25b3142`。無cap基準及並行方案都保留。

每case的 `native.json` 保存paths／front state／搜尋counts，`timeline.json` 保存全部event／中間footprint／reservations／data lifetime與等待，`program.json` 保存全部原gate與classical DAG；`summary.json`／`timing.json`／`journal.jsonl` 分開記實際時間。Nested search／scorer／model counters不能重複加總。[只讀verify](verify.py)重建來源、重播已存clock並重算signed channel與全輸出，**不重新routing或physical compile**，且不改寫analysis。

本輪 **6 new native research routes**（每layout原碼／patch關閉／TA各1）、**0 physical compiles、0 Monte Carlo／decode、0 new shots，μ=0**。六項新驗證測試與既有13項TA契約共19項先通過。[完整suite434項一次通過](tests.log)（312.96s）；兩layout只讀clock／邏輯重播及舊27artifacts／5歷史導航／135runtime核對通過，見[checks](checks.json)／[SNAPSHOT](SNAPSHOT.json)。軟體suite仍會執行其既有p0／確定性fixtures，與研究shots分開；本輪不新增noise或DEM pilot。

這是助教指定tile模型與完整logical channel的支持，未新增S†的physical lattice-surgery circuit／fault-distance資格。[支援帳](support.json)逐份保留原7個公開QASMBench來源／hash：TA完整來源目前2／7（先前qec_en＋本輪error_correction），其餘未在此profile執行，feedback拒絕保留，不因alphabet可接受就升格。舊T／feedback與其他gate physical拒絕分母仍在，舊actual-native physical支持仍3／10；不冒充完整公開corpus已全通過。SCMR slots、TA time steps分欄；LSτ、QEC rounds、Stim TICK、H-layer／block-z轉換與ns均null。

## 重播

Python3.12.16與原`requirements-lock.txt`。正常只需這一個只讀入口：

```bash
.venv/bin/python results/ta_complete_2026-12-09/verify.py
```

`run.py prepare/run/analyze`是本批凍結的實驗產生工具，會建立protocol／raw／analysis；其中舊`verify`選項亦為產生analysis的同義入口，**不可用於已封存資料的只讀重播**。不要對本目錄再執行它們；新研究必須用新目錄／設計，不能刪掉freeze重跑。上列`verify.py`是run後新增的只讀reader，其程式及全部交付內容由SNAPSHOT／Git固定，不假裝是在原routing前就存在。

前一輪TA snapshot把五個會更新的入口頁也列入current-byte檢查；本輪不改寫其舊manifest／reader，新的只讀入口改用publication `36eab532ea0abb1566dd47888367facd7f02cc20`核對那五份歷史bytes，另外27項研究artifacts與135份runtime仍比對當前bytes。這保留原快照，也讓README／方向／AGENTS可以正常更新。舊`verify_snapshot.py`若單獨使用，需在原commit的checkout；目前工作分支請用上列新入口。

## 方法與下一步

本輪重新核對 [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1) II-B／III-C（方向／patch時間與loose scheduling）、[Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3) rules／AppendixA（tile動作與近似時間單位）、[Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6) §3.3（path／kink與logical作用的既有連結）。沿用pinned DASCOT原碼／先前[文獻ledger](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)；未執行這些原方法artifact，不宣稱lookahead、orientation或下界為新意。本輪不把TA表的S†1冒充上述原文已提供我們的physical實作。

下一個必要增量應是：在同一助教profile下，找**完整來源確實有資源取捨與時間gap**，或補尚缺的原定完整gate／physical protocol支持；先固定原生候選與CPU預算再做方法比較。不要再在qec_en／此來源或已達下界的graph-state做seed／weight救結果，不重開secondary noisy／DEM線，不修改舊簡報或同學分支。
