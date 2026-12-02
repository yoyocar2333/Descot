# 原生DASCOT直接使用方向state與實際選中路徑

2026-12-02，Asia/Taipei。接續[同來源FT時間軸](NATIVE_FT_TIMELINE_2026-12-02_ZH.md)，本輪完成下一個實作增量：**每個原生front由完整來源進度計算X/Z方向，原Dijkstra依該方向選端點；選出的全部XY頂點原樣進入兩slice backend。** 不再將原生路徑換成canonical路徑，原driver／enumeration-SA／criticality／亂數政策不變。

![實測原生方向與路徑](figures/native_port_state_2026-12-02.png)

圖是完整公開hs4的第一個原生slot。左邊仍是原SCMR模型的合法排程；放進目前來源H造成的實際方向後，固定control端點不相容。右邊為新optional方向模式的原生選路與實際兩臂時間lift，不代表原論文的抽象模型有錯。

## 修改原碼的範圍

固定[wisq@97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。在獨立worktree先套既有15行observer，再套[本輪patch](../patches/wisq-native-port-state-v1.patch)：**diff為15行新增、2行刪除（含2處neighbor函式名稱替換），淨增13行**。原作者checkout乾淨。

| 原碼位置 | 實際處理 |
|---|---|
| `sim_anneal_route` | 尾端optional `front_state=None`；每個front呼叫來源state adapter，取得同位置、附不可變方向tuple的mapping |
| `route_gate` | 無方向tuple時保留原control vertical／target horizontal；啟用時依qubit方向交換相應neighbor函式 |
| 原Dijkstra、路徑長度、端點候選迴圈 | 沿用原碼；沒有固定canonical reroute、L-turn權重或額外候選生成器 |
| `try_order`、`best_realizable_set_found`、criticality、SA與其他原函式 | AST逐一一致；包括原`shortest_path` helper。Active profile固定原`initial_order=random`，不把其他未整合方向heuristic模式冒充已驗證 |
| default／unit-time模式 | callback省略、mapping無方向tuple，保持既有決策；下列兩個完整default records逐欄對上 |

`PortMapping`的mapping值不變，方向用tuple保存。`FrontState`從剩餘routed IDs推回已完成CX集合，在完整source DAG上做已宣告的H-first／virtual closure；保存done／ready IDs、方向、位置、Pauli frame及terminal-readout-ready IDs。每次核對原生front與完整DAG一致，位置若改變而沒有movement協議就拒絕。此closure是既有受限H-first profile，不聲稱一般異步混合H/CX scheduler。

Native active profile只支持本例完整H／X／CX／terminal readout。含T／TDG、feedback或不支持gate保留來源並拒絕physical lowering；default含T回歸不等於已實作其magic-state供應、校正或FT操作。

## 先證明原模式不變

| 完整default檢查 | 原凍結schedule SHA256 | 本輪結果 |
|---|---|---|
| hs4 | `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` | 全部paths／observer／搜尋與score counters／最終Python+NumPy RNG hash逐欄相同，僅wall timing不同 |
| 3_17_13 Compact，含T／TDG | `fc4d74f6718596a1554bd313f7c79efb0140408316f9bfa7706cabcd1a6fb41c` | 同上；36個來源操作與含T路由的完整既有reference保留 |

這兩次是新patch必要的default regression研究呼叫，不重跑84組等價批次，也不是重新調參／救seed。可審查證據在[default checks](../results/native_port_state_2026-12-02/default_reference_checks.json)。

## 從實際native path到backend

同一完整hs4、固定11×11 board、data座標(0,0)、(3,3)、(6,6)、(9,9)，沿用seed1及原無cap參數。來源SHA256仍為`f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63`，QASMBench revision仍為`357b942396d5c2b7cbc1c229c585a6ef5ccaebac`。

| native slot | source CX群組 | 實際方向state | control／target-neighbor方向 |
|---|---|---|---|
| 0 | 8,9 | [1,0,1,0] | control沿X軸，target沿X軸；分別接其X、Z牆 |
| 1 | 21,20 | [0,1,0,1] | control沿Y軸，target沿Y軸；分別接其X、Z牆 |

例如CX8選中ancilla path為`[1,12,23,34,35]`，加兩端data後的XY為(0,0)→(1,0)→(1,1)→(1,2)→(1,3)→(2,3)→(3,3)。在第一個既有turn(1,0)加入一次向前temporal edge，把前後兩臂放在z=1／z=2；**不增加任何XY頂點**。四個CX皆通過方向、完整中間footprint、board、其他live data、同時群組衝突及source identity檢查。

此lift採用既有兩slice／單一odd-kink backend契約。沒有turn或無法滿足契約就拒絕，不另外繞路、插任意rotation、裁掉並行gate或偷偷序列化。第一個turn只是事前固定的lowering規則，不是最佳pivot搜尋；既有canonical候選及全部原凍結plans保持可用，不能把不同pivot的資源差說成同pool／同CPU搜尋改善。

## 完整來源及相位驗證

實際編譯5份完整ideal電路：原4個Z輸出及4個conjugate-X qualification circuits。全部都保留32個來源操作、完整data memory與H/CX composition；X generator variants只改資格驗證用的輸入／輸出basis，不當成另外4個benchmark家族。

每份有4個完整observable relations及3,672個detector flows。Baseline signed flows檢查一次，再以已知F2 Pauli傳播同時追蹤4個signed-input probes與4個末端physical logical-fault probes，涵蓋16種輸入符號。原Z電路另逐一核對全部4個原始classical outputs、X frame符號與source tableau；4個conjugate-X targets皆在實際compiled observable span內。全5份均通過，phase與原X gates不靠刪除或換gate處理。

Stim signed baseline API內部用256個隨機測試，每call有文件明列的2^-256 false-accept界；不稱絕對確定性證明。Pauli差分本身是標準、確定性的Clifford代數，非本輪新意。沒有呼叫compiled sampler、noise或decoder。

**d=3是所用backend template的nominal distance；本輪沒有重新量測新geometry的fault distance，該欄為null。** 未以新的noisy／DEM實驗補上，沒有完整FT可靠度或decoded any-error改善主張。Identity patch rotation／movement協議亦尚未加入；20個logical H牆型交換不能改稱identity rotation。

## 實測品質：時間持平，幾何實作確實改變

| 完整同來源指標 | 前次canonical lowering | 本次actual-native-XY lowering |
|---|---:|---:|
| SCMR slots／H layers／block-z | 2／7／27 | 2／7／27 |
| Stim TICK／emitted moments | 636／637 | 636／637 |
| actual physical sites | 620 | 618 |
| data lifetime，patch·moments | 2548 | 2548 |
| logical protected idle，patch·moments | 560 | 560 |
| source H wall exchanges | 20 | 20 |
| cubes／pipes | 136／136 | 136／136 |
| τ／QEC rounds／固定ns | null | null |
| measured fault distance | 既有canonical distance3資格可追溯 | null |

本例makespan持平：單一development幾何對照為勝0／平1／負0，**不是scheduler效能統計**。618sites只說明不同時空lift的實際使用量，不當作排程收益或容錯優勢。兩種lowering、原本更好並行候選與無cap基準均保留；未用新seed、候選裁切或L-turn權重製造改善。

新oriented schedule hash為`17bc3c93e38d63b0cc20b651562d7e7f3afc308230ce5665f171adcaa14a032f`；main ideal hash為`4012a17b965e4dca9faf132c42b434aea0e84bc5140ca0f172aa1258cb4638b3`，與前次canonical理想電路bytes不同，故本輪確實新編譯及驗證相位，未直接套用其distance資格。

## 計時、測試與呼叫帳

Python3.12.14及完整固定依賴。原生oriented routing wall 0.000691652秒，其中scorer 0.000002413秒、來源state callback 0.000095193秒、其他搜尋0.000594046秒；source/path lowering 0.000254940秒。Main graph lowering0.028976秒、physical compile18.640024秒、ideal/probe qualification40.351537秒。其餘4份compile與qualification分列於[timing](../results/native_port_state_2026-12-02/timing.json)，不混成搜尋CPU budget。時間軸驗證／artifact I/O未獨立量測，保留為未量測，不填0。

Routing及5份physical compilation為串行、在完整回歸開始前完成；qualification與回歸部分重疊，wall measurements只作呼叫帳，不比較平台或政策速度。**完整suite297 passed（289.98秒），封存後artifact test另1 passed（0.96秒），合計298項覆蓋**；獨立重播全部5份圖／slice／basis／probes不新routing／compile／shots。

本輪研究共**3次native routes**（2default controls＋1oriented）、**5次ideal physical compilations**（1benchmark＋4相位資格驗證）、**0 new shots**、0新noisy compilations、μ=0。Counts／CI、新noisy／DEM hashes=null。軟體suite中的舊physical／p=0 tests另屬回歸，不算新研究取樣。全部167份raw檔案、source／plan／code／time-profile hashes、seeds／停止規則及journal隨結果提交，見[重現入口](../results/native_port_state_2026-12-02/README_ZH.md)。

## 原文依據與研究決策

- [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，§2.1、§4.3／Algorithms2–3：本輪保持其front／routing-order search／criticality／Dijkstra；既有固定方向端點不是新發現。
- [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)，§II-B、§III-C：方向與patch操作時間已有先例，未在本輪重現artifact或共同域效能比較。
- [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)，§3.3／Theorem1、§3.5.5：本輪重新核對不同boundary與odd kink的CNOT條件，使用受限兩slice契約，不稱新3D routing、轉彎懲罰或Hamada完整方法重現；沒有呼叫其原生kernel或另做lookahead。
- [Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3)：leading-order tile時間不可直接換成本backend TICK／QEC／ns。[固定TQEC](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb)提供gadgets、composition與physical compiler；本組新增native狀態接線、實際XY lowering、觀測及驗證。其餘文獻與未完成原方法控制仍見[既有文獻門檻](RELATED_WORK_2026-11-16_GATE_ZH.md)。

此增量關閉的是**本受限來源的原生方向／實際XY接線門檻**，沒有產生makespan改善訊號，故不在這個case調權重／救seed。保留它作回歸；下一步補protocol／distance資格及可支持的操作時間，尋找backend完整支持且有真實不同makespan競爭排程的公開來源，再凍結一個有機制的原生time-aware對照。含T與feedback支援分母、完整公開benchmark／原方法／held-out要求保留；secondary DEM/readout線不自動續開，舊簡報不變。

## 中斷後恢復及實際提交

[中斷交接紀錄](updates/2026-12-02-native-port-state-checkpoint-blocked.md)保留當時的未提交狀態。環境恢復後，本輪117份runtime、167份raw及415098-byte ZIP均精確對上原freeze／manifest／SHA；這次沒有重造或重跑研究批次。Venv與依賴其實仍在，缺少的是symlink指向的Python3.12.14直譯器；補回同版本後，所有lock／backend版本核對通過。部分暫存logs沒有保留，因此重跑軟體suite和compile-free／sampling-free重播，保存新logs；恢復後的實際回報見[verification](../results/native_port_state_2026-12-02/verification.json)。

中斷前觀察到的297＋1項與289.98／0.96秒保留為歷史值；不能當成恢復後的新elapsed。新時間軸／artifact I/O原來沒有獨立量測，仍為null。本次恢復**0新research routes、0新physical compilations、0 new shots**，原3routes／5ideal compiles的呼叫帳保持原樣。

恢復後**完整suite298 passed（265.55秒）**，五份ideal／basis／probe compile-free replay再次通過，兩份新logs隨本次提交。117份main runtime bytes精確對上已提交source／raw checkpoint `1e60df8b42f7e73a434135a3ed603e10a267bd3f`；原167份raw與ZIP SHA也完整一致。原始audit中`full_physical_profile_supported`仍指舊homogeneous-CX profile；本次支援範圍由`native_ports_exact_xy_two_slice_v1`及其資格紀錄判定，不改寫舊audit，也不因此宣稱新geometry的fault distance已通過。
