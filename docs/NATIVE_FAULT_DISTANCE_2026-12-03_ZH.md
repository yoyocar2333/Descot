# 實際原生路徑的結構故障距離資格

日期：2026-12-03（Asia/Taipei）。接續[原生方向與實際XY接線](NATIVE_PORT_STATE_2026-12-02_ZH.md)，本輪為**原封不動的五份完整ideal電路**加入可重播的局部故障距離證書。公開hs4全部32操作、4原始輸出與完整存活／事件紀錄沿用；沒有換route、幾何、seed或候選，也沒有調reward。

**結果：在事前凍結的局部Pauli故障集合與各完整observable basis內，五份電路的minimum undetected circuit-fault weight均精確為3。** 每份排除所有weight1／2的未偵測邏輯翻轉，並為全部4個observable各找到weight3上界witness。這補上前次只有nominal d=3的幾何資格缺口；原始meta中的`verified_fault_distance=null`保留歷史，不改寫凍結結果，也不將這份有範圍的證書升格為通用任意輸入FT定理。

## 本輪新增能力及精確範圍

[native_fault_distance.py](../native_fault_distance.py)從完整physical circuit向後傳播二進位Pauli敏感度，保存每一故障的detector syndrome及完整observable flip vector。這是已知Clifford／F2代數與syndrome collision分析，不是新scheduler、decoder或讀出成本。

[fault support](../results/native_fault_distance_2026-12-03/fault_support.json)在執行前隨[protocol／freeze](../results/native_fault_distance_2026-12-03/protocol.json)固定：

| 故障位置 | 一個elementary fault的定義 |
|---|---|
| 每個R／RX／H／X／Y／Z的單一target之後 | X、Y或Z之一；reset後的無效／等價Pauli仍保留計數 |
| 每個CX／CZ pair之後 | 15種非II tensor-Pauli之一，**兩qubit相關Pauli仍只算一個gate fault** |
| 每個M／MX的單一target | 一個reported-bit flip；此類別不額外假設post-measurement state fault |
| 每個Stim TICK之後、每個declared physical site | X／Y／Z之一，包含active與idle sites；尚未初始化或已無後續影響的故障仍可得到零signature |

單位是elementary fault數，既不是physical Pauli weight，也不是錯誤機率、decoder失敗數或QEC rounds。未涵蓋leakage、crosstalk、跨location相關故障、magic-state及未支援physical gates。其他gate／classical control／stochastic noise會拒絕，沒有靜默刪除。所有位置的通道都檢查，不只測末端witness；後者僅用來給出上界。

Fault support沒有probabilities，沒有建立noisy circuit或DEM，也沒有把此結果加入scorer、selector或校準。其hash為`daca9b1535577b53ab48629a6ad5a2cdacd661b803a2342dd823de69dd280cad`；原時間profile hash、source／plan及五份ideal hashes另外固定。支援的bulk gate instruction必須是disjoint targets；Stim雖容許在同一instruction串接共享target的序列，其subgate fault位置不在本profile已實作域，故明確拒絕。五份實際輸入全部符合此條件。

## 為什麼能排除所有兩故障組合

每個fault保存signature `(D,L)`：`D`包含全部3,672個detectors，`L`包含該case全部4個observables。Pauli故障的效果以XOR組合：兩個fault未被偵測的必要充分條件是兩者`D`相同。完整枚舉後：

1. 沒有`D=0,L≠0`的單故障。
2. 任何相同`D`的fault，其`L`也相同，故兩者XOR後不會造成未偵測的observable翻轉。
3. 實際三個末端readout-report faults可使`D=0,L≠0`，並用獨立的**向前**Pauli-frame重播核對。

因此本故障集合的lower bound與upper bound均為3。這不是只跑graphlike近似或抽幾個fault；所有15種兩qubit Pauli都保留，也沒有將「找不到小fault」直接填成3。軟體測試另以d=5 memory檢查：只有≥3下界而沒有3-fault witness時，程式的exact-distance／upper-bound必須維持null。

## 完整basis與實測結果

五份case是**同一個已看過的development來源**：原4個Z輸出加4個conjugate-X generator資格驗證，不是五個獨立workload家族。輸入與末端basis、原來源／frame／phase驗證仍使用前次凍結紀錄；原signed-baseline檢查的Stim API界限亦不被本輪改稱為絕對確定性定理。

每份完整檢查**1,370,956個elementary fault channels**：187,764個gate／prep之後的Pauli、4,048個measurement-report flips、1,179,144個TICK-site Pauli。主批次合計6,854,780個通道。

| 完整case | Signature classes | 完整detectors／observables | 排除weight1／2 | Weight3 witness覆蓋 | 本fault set距離 |
|---|---:|---:|---|---|---:|
| original_z | 51,637 | 3672／4 | 通過 | 全部4 observables | 3 |
| conjugate_x0 | 51,643 | 3672／4 | 通過 | 全部4 observables | 3 |
| conjugate_x1 | 51,643 | 3672／4 | 通過 | 全部4 observables | 3 |
| conjugate_x2 | 51,643 | 3672／4 | 通過 | 全部4 observables | 3 |
| conjugate_x3 | 51,643 | 3672／4 | 通過 | 全部4 observables | 3 |

例如original_z有一組witness是flattened instruction5977的三個report targets：physical sites8、23、38，absolute measurement indices4012、4015、4018。向前重播得到detector flips=0、observable flip mask=2；mask是compiled observable順序，不直接冒充原始classical bit編號。其餘輸出的witness及完整case紀錄皆在raw，不以這一組代替完整basis。

Raw以等價signature classes儲存**每一signature、multiplicity及canonical representative location**，省略重複行而不省略fault類別。所有原始locations可由固定ideal檔及enumerator完整再生；multiplicity僅是枚舉帳，不作機率或風險成本。下界分析使用全部detectors；另以Stim原生`detecting_regions`，對所有4 observables、事前固定的D0／D1836／D3671，在7個固定TICK邊界與全部618sites的X/Z敏感度交叉核對。這是原生Pauli region接口，不是DEM轉換。小型軟體測試另逐fault比對向後與獨立向前方法，涵蓋H／CX／CZ／reset／measurement。

## 既有品質與時間數據保持原樣

| 指標 | 本輪政策 |
|---|---|
| 完整公開來源 | QASMBench hs4 revision357b942，全部32操作／4輸出不變 |
| 原生DASCOT | wisq97c12a5＋既有小patch；本輪0次routing，不改原driver／enumeration-SA／mapping／path primitives |
| 實際路徑／plan | hash仍`17bc3c93…`／`4f05002a…`；無cap、更好並行候選與canonical控制保留 |
| SCMR slots／H layers／template blocks-z | 2／7／27，未重新轉譯 |
| Stim TICK／emitted moments | 636／637；未改善makespan |
| physical sites／data lifetime／protected idle | 618／2548 patch·moments／560 patch·moments，不當新資源收益 |
| LS τ／QEC rounds／固定ns | null；沒有新增換算 |
| identity patch rotation／movement | 仍未支援，不把logical H當identity rotation |
| 泛用scheduler μ／noise／decoder | μ=0，noise／decoder=null；未新增成本或取樣 |

最終主批次每份結構資格化2.36–2.48秒，五份串行合計12.21秒，個別elapsed列於[timing](../results/native_fault_distance_2026-12-03/timing.json)；包含枚舉／syndrome grouping／witness搜尋及獨立checks。Routing、scorer、lowering、physical compile、calibration、Monte Carlo／decode皆為**0次呼叫**；artifact I/O未獨立量測填null。此時間不是同CPU排程比較，不能推導新方法較快。

## 凍結、重播與軟體修正紀錄

使用Python3.12.14與原59個固定依賴，TQEC commit50fa221、Stim1.16.0保持原版本。原venv仍在，本次補回其缺少的相同版本直譯器並核對lock。119份runtime／測試／lock hashes、完整fault support、source／plan／time-profile／ideal及停止規則皆在計算前固定。

第一批五份analysis已完成，但verify把Python tuple和JSON list直接比較而失敗；這不是距離結果失敗。保留[attempt1 capsule](../results/native_fault_distance_2026-12-03/attempt1/protocol.json)、原runner／test source hashes、journal、timing與錯誤log，修verify的canonical JSON比較並加一項回歸，再以fresh freeze重跑。第二批五份及其replay都通過，完整suite308 passed（258.78秒）。發布前再把bulk-disjoint輸入契約加成明確拒絕guard與兩個負面測試，以第三個fresh freeze形成最終主批次。三批的summary與全部10個raw檔案**逐byte相同**，沒有修fault集合／幾何／seed／敏感度計算來救結果。

兩個開發capsules皆保留原protocol／freeze／結果／journal／timing，以及差異來源檔的hash吻合快照；119份frozen sources均能精確還原。Raw透過[attempt1逐檔hash aliases](../results/native_fault_distance_2026-12-03/attempt1/raw_aliases.json)與[attempt2 aliases](../results/native_fault_distance_2026-12-03/attempt2/raw_aliases.json)共用final payload，能還原三批；兩個原本的本地attempt目錄也保留。

研究呼叫帳為：attempt1主掃描5、其失敗重播已掃描1；attempt2主掃描5、成功重播5；release主掃描5、成功重播5，合計**26次deterministic structural scans**。第一次從repo根目錄收集pytest誤收封存source裡同名tests；錯誤log保留，改用正式`tests/`目錄，不刪除任何舊檔或測試。最終suite與重播的實際logs見[驗證彙整](../results/native_fault_distance_2026-12-03/verification.json)。完整suite內既有physical／p=0及新小型distance fixtures屬軟體回歸，與這26次研究掃描及shots分帳。

**0新native routes、0 lowering／physical compilations、0 noisy compilations、0 DEM／sampler／decoder calls、0 new shots。** Counts／CI／新noisy／DEM hashes=null。這次完成的是primary時間模型所需的幾何資格，不恢復secondary DEM／讀出敏感成本線。

最終完整suite **310 passed（257.95秒）**，其中12項為本增量的targeted checks；全部五份certificate／catalog replay通過。21個archives完整SHA／CRC核對通過，原117份runtime及原167份raw未改。測試、重播與恢復logs皆隨提交。

## 方法歸屬與下一個門檻

- 原[ DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)與wisq提供原生routing；本輪不改其決策。Lookahead、方向感知已有先例。
- [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)的boundary／odd-kink條件及TQEC gadgets／composition／physical compiler是原作者工作；本輪驗證既有actual-XY受限lowering的五份成品，不主張新增routing protocol。
- [Stim1.16 tag API文件](https://github.com/quantumlib/Stim/blob/v1.16.0/doc/python_api_reference_vDev.md)及安裝版docstrings提供exact Pauli detecting regions。此次使用的二進位傳播／syndrome碰撞是標準工具；本組新增可重播枚舉、完整basis證書、獨立checks及來源／時間帳。
- O3LS2604.15099v1、Litinski1808.02892v3及Herzog2512.04169v1的方向／時間／movement先例與限制沿用[方向文件](POST_REPORT_DIRECTION_2026-11-30_ZH.md)及[同學版本審查](PEER_PLAN1202_REVIEW_2026-12-02_ZH.md)，不以本輪查核補成未執行的artifact對照。

本輪可以保留actual-native-XY profile作**在明確fault set／basis下通過距離資格的控制**。下一步是有完整backend依據的identity rotation／movement與中間footprint／duration，再尋找完整支持、有真實不同makespan候選的公開來源；固定設計與CPU預算後才進time-aware selector比較。含T／feedback、原方法對照、來源家族隔離held-out及更廣泛FT可靠度門檻仍保留。舊簡報不變，沒有新PPT或Appendix。
