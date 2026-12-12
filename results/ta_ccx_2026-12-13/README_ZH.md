# 完整 Simon 的 CCX 宏展開與原生 DASCOT 時間模型

本輪把既有公開 `simon_n6` 從「CCX 不支援」推進到**完整來源可執行的助教成本模型**：24 原操作、兩個 CCX、六條 wire／六個原輸出全保留；標準 CCX 展開後為 56 事件。沿用原生 DASCOT 的 driver、mapping、enumeration／SA、R1、Dijkstra 與凍結 TA compiler，沒有加入新 selector。

| 指標 | 本輪實測 |
|---|---:|
| 助教模型 time step | **138** |
| compile wall seconds | **0.025684197** |
| 原生 unit-time 對照 | 22 SCMR slots（不同時間模型，不換算成138） |
| 完整邏輯作用／輸出 | 64×64 任意輸入 operator；64 個完整六位元輸出 POVM effects |
| 軟體測試 | **483 項通過，305.51s**；含9個新增 contracts |

這是可重現的完整 CCX-source／時間模型支援，**不是 physical coded T／CCX 資格或已證明 makespan 改善**。TQEC／decoder／noise 門檻不升格；Stim TICK、QEC rounds、LS τ、ns 與 physical ideal hash 均未產生。先前完整終端 Pauli 回授、120／122／124 停止結果、同學分支與舊簡報全部保留。

## 原始碼沿用與本輪改動

| 部分 | 沿用的現有實作 | 新增內容 |
|---|---|---|
| Mapping／layout | wisq97c12a5 `architecture.square_sparse_layout`、`phased_graph.build_phased_map`，包含全部6宣告wires | 原始mapping一次，seed1001；先凍結 mapping 再 routing，不挑替代配置 |
| Driver／search／paths | 原 `sim_anneal_route`／enumeration-SA／criticality／Dijkstra；凍結 trace＋TA patch | 沒有新reward／候選；只觀察真正已嘗試的 pool。[隔離原碼diff](native.diff)可直接review |
| CCX frontend | pinned Qiskit2.5.2 的 `CCXGate.definition`，非本組新分解 | [lowering.py](lowering.py)保留完整source map，每個CCX前後在原3wires放零成本barrier，維持原atomic macro依賴 |
| 時間／資源 | `ta_cost/model.py`／`profile.json`／`verify.py`原bytes；沒有修改`ta_cost/` | [run.py](run.py)接入完整來源、原生控制、計時與完整複數operator／讀出資格 |
| 重播與因果帳 | 原12/11 event-DAG reader，全部route／search入口禁止 | [verify.py](verify.py)重播全部source／pool／leases；[analysis/](analysis/)是另行明標的事後既有工具重用，不是預測器 |

CCX 使用完整標準分解，不使用省略相對相位的 Toffoli 近似。每個 CCX 為6CX／4T／3T†／2H，外加兩個只約束原macro wires的barriers；原來其他qubits可並行的操作不被全域barrier封住。兩個CCX合計12CX／8T／6T†／4H，原source的2CX／6H／6X／2barrier／6量測完全保留。最終56事件包含14CX、8T、6T†、10H、6X、6barrier、6量測；沒有抽 kernel 或刪掉 T。

[原始 Simon](../../benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm)固定於 QASMBench `357b942396d5c2b7cbc1c229c585a6ef5ccaebac`，SHA256 `756eee6bf939d1b5879da3ff1bae66cfd2599b9b96515f336ecde6f9ca512fc9`；[來源manifest／license／notice](../../benchmarks/public_2026-11-02/manifest.json)原樣保留。[lowered.qasm](lowered.qasm)明標為 derivative，不取代原來源；[macro_map.json](macro_map.json)保留24→56的每個原source ID、qubits、clbits與完整CCX定義。無輸出新增／刪除；q5只有barrier／量測，仍映射並存活到138，不能刪掉它節省資源。

## 凍結資源、預算及原生重現

[protocol.json](protocol.json)／[freeze.json](freeze.json)在研究routing前固定程式／版本、完整來源、分解、layout、mapping政策、seeds、停止規則與語義驗證。Mapping結果另由[mapping_freeze.json](mapping_freeze.json)在所有新來源routing前凍結。

固定原6-wire SquareSparse **9×9 board／6 live data／16 cold factory sites**。原架構有9個可放data的faces，只使用映射的6個；沒有額外cap、free magic或大量事前準備。所有 factory sites 均保留在資源帳，不移除較好的原路徑。TA成本仍為CX2、T/T†1且需Z接觸prepared magic、準備10、逐鄰Move1、H0交換XZ、S/S†1需空Z鄰居、Rotate3需連續helper；這是使用者指定的抽象model，不是TQEC物理協議。理想magic／校正frame是既有模型假設，尚未驗證physical injection或classical correction latency。

原生routing固定seed1、temperature10／cooling0.1／termination0.1／order_fraction1／timeout300s；model上限10000步。沒有換seed、調weight、救layout或續跑已停止的bound／ready-group selector。Mapping與路由timeout是計算停止規則，不是硬體限制。

先重現舊作者來源 unit-time hash，再跑新完整來源原碼／patch-off；二者22slots的**全部 paths／orders／counts／最終RNG一致**。研究共1mapping、4routes（舊hash control＋新original＋off＋TA）；沒有把controls當新applications。TA mode保留24fronts、44實際order trials、252次route_gate calls（含168 model feasibility probes）。計算量、wall time與TA quantum-model時間分帳，不以evaluation units冒充相同CPU比較。Unit-time controls只核對原生routed-gate projection的default行為，不將其22slots稱為完整macro的FT makespan。

## 完整事件與候選證據

14個magic states各實際準備一次，44次逐鄰magic Move、14CX、14T/T†與全部局部操作／量測均保留。6data×138＝828 data-patch-steps，其中714 protected-idle；全部中間leases合計640 tile-steps（含重疊，不等於占用聯集），完整allocated聯集為3408 tile-steps，逐時包含6data、16保留factory sites與所有中間footprint。

兩個CCX宏的完整時段分別為 **[4,70)＝66步** 與 **[70,138)＝68步**。不能把標準CCX分解相同理解成完整執行成本必然相同：本模型仍包含當時magic inventory、供應政策及運送等待。這是保存時序的觀察，沒有以單一決策宣稱因果改善。

保存pool按ordered gate/path tuples去重後，24front合計32個candidates。6個front有多個tuple，但4處只是相同幾何／選中gate集合的排列差異；**真正不同gate subsets只有time61與127兩處**，各3份合法原候選。不能把6處全算成新的競爭，或把32candidates當32個完整applications。

| time | 原生候選R1／routed gate IDs | 意義 |
|---:|---|---|
| 61 | 12／[13]、11／[10]、12／[12] | 原R1取第一次最大值；不同T選擇與實際path皆保留 |
| 127 | 1／[23]、2／[25]、2／[26] | 同樣存在原criticality tie；本輪沒有改選或跑counterfactual完整排程 |

R1是原 `build_crit_dict_fast`／`criticality_fast` 的remaining-chain權重總和，不是time step。完整保存的[pool.json.gz](pool.json.gz)沒有丟棄更長或其他合法路徑；reader對32份候選各重播launch／硬資源合法性，未呼叫新path search。

只看宣告primitive durations的source-DAG界為36；加入實際transport的source spans為62、實際magic links為66、加入**已觀察到的需求供應政策**後為138，所有actor starts精確對上、未解釋gap全為0。[完整事後event-DAG](analysis/certificate.json)因此能說明現有完整時間，但**36→138不是可改善102步的證明**；它不是全域硬體最優界，也不是decision前可用的score。兩處真候選尚未完成不同完整makespan／相同CPU的比較，不能以local path或T結束較早就宣布收益。

## 邏輯資格、計時與取樣帳

原source、exact lowered source、按TA時序重建的完整logical circuit，三者64×64任意輸入複數operators直接比對；最大誤差 `2.498001805406602e-16`。每個原source CCX的8×8完整相位亦驗證，不只比truth table。64個原始六位元輸出POVM effects最大誤差 `1.249000902703301e-16`，包含任意input coherences；零輸入的16個非零字串各約1/16，保留全部6bits，不把少量parity當完整輸出。這些是**解析ideal logical結果，非shots或decoded counts**。

[logical_certificate.json](logical_certificate.json)與[完整三份operators](logical_operators.npz)可重播；micro-Move上的source_id是所屬T的transport，不能重複算成新的logical gate。原macro完整前置依賴、全部data lifetime與原classical output destinations均逐一核對。

| wall seconds | 實測／計時範圍 |
|---|---:|
| 完整compile | 0.025684197：含重新CCX lowering／完整DAG、clock初始化、原生driver／事件lowering與record；warm imports後，排除mapping／controls／I/O／資格驗證 |
| frontend | 0.006988788 |
| native driver，含model／scorer | 0.018401478 |
| model lowering（driver內） | 0.012292242 |
| native R1 scorer（driver內） | 0.000011545 |
| pool observer（driver內） | 0.001129659 |
| mapping（另列） | 0.000693523 |
| 完整logical資格（另列） | 0.017467484 |
| 事後完整DAG certificate（另列） | 0.010516095 |

上述nested timing不能全部相加，n=1/shared host，不是method speedup或equal-CPU比較。[clock_domains.json](clock_domains.json)將22個SCMR projection slots、138個TA steps、H10個logical源事件、H physical layers／block-z／QEC rounds／Stim TICK與compile seconds各有意義；後四種本輪未編譯，填null，不跨單位換算。

完整`pytest -q tests`一次483項通過（305.51s），含9個新contracts；完整source／clock／all candidate replay及事後graph reader皆通過。先前310項SNAPSHOT逐byte不變；[新快照](SNAPSHOT.json)保留source／plan／程式／time-profile／raw與舊hash鏈。五個mutable導航頁沿用historical publication政策，不改舊manifest。

**0 new shots、0 physical compile、0 MC／decode／DEM**，μ=0；noise／decoder／counts／CI／physical ideal／noisy／DEM hashes均null。沒有續開次要readout／DEM線。完整source ideal作用通過不等於encoded T／fault distance或完整decoded any-error改善。

## 文獻與門檻

本輪是完整source adapter／既有cost model整合，標準CCX分解及lookahead／orientation scheduling均不當創新：

| 精確版本／artifact | 重疊、採用與尚未確認 |
|---|---|
| DASCOT [arXiv2311.18042v3，2025-04-28](https://arxiv.org/html/2311.18042v3)；wisq97c12a5 | 原生mapping／driver／criticality／enumeration-SA／路徑原樣沿用；本輪沒有改作者的搜尋規則 |
| [Qiskit CCX官方文件](https://quantum.cloud.ibm.com/docs/en/api/qiskit/qiskit.circuit.library.CCXGate)；實際pinned Qiskit2.5.2 | 標準Toffoli、little-endian與完整matrix已有；本輪freeze的是實際installed definition與完整QASM／matrix hashes，非以latest文件當pinned artifact |
| O3LS [2604.15099v1，2026-04-16](https://arxiv.org/html/2604.15099v1) | 時間／orientation／rotation與lookahead已有先例；本輪未新增其同CPU完整方法重現 |
| Litinski [1808.02892v3，2019-02-03](https://arxiv.org/html/1808.02892v3) | tile time、magic供應／Clifford correction與classical處理已有；TA表是使用者指定模型，不直接等同該文τ／QEC cycles |
| Hamada [2401.15829v6，2026-04-06](https://arxiv.org/html/2401.15829v6) | 3D routing／lookahead已有；原定方法共同資源／CPU對照與artifact差異仍見[既有文獻門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)，不以本輪admission代替 |

探索時檢查的QASMBench teleportation含T／S，OpenQASM teleport含一般U3；未刪除這些準備操作或冒充可physical編譯。沒有將這些未採用來源增加到成功分母。本輪實際run的是原定七份benchmark中的Simon。

## 重播、覆蓋與下一步

```bash
.venv/bin/python results/ta_ccx_2026-12-13/verify.py
.venv/bin/python results/ta_ccx_2026-12-13/analysis/run.py
.venv/bin/python -m pytest -q tests/test_ccx_source.py
```

前兩個對交付的現有records只讀，不新mapping／routing／compile；analysis首次生成與事後閱讀分開記錄，不是pre-search forecast。`run.py prepare/run`只接受未開始的新設計目錄／隔離working copy，不能覆蓋本交付。

[分母與未完成項](support.json)：舊literal TA profile仍2／7；新增exact-CCX frontend在Simon完成1／7，二者聯集的完整TA model資格為3／7，**非physical3／7**。原native physical3／10與終端Pauli extension1／10分開保留，不提升physical T。全部已見來源只供development，原held-out仍封存，不把來源尺寸或候選數當獨立家族。

下一步以此兩處真實競爭為開發入口，先事前凍結原方法共同來源／資源／CPU比較與完整時間評估設計；已有失敗selector不因新名稱／seed重啟，不能以source-only gap或local更短path決定勝負。Physical T／magic-state／correction資格仍為必要後續，尚未以模型時間收益替代。
