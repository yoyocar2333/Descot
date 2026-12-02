# 完整公開來源接入原生DASCOT與FT時間軸

2026-12-02，Asia/Taipei。依[11/30方向](POST_REPORT_DIRECTION_2026-11-30_ZH.md)，本輪重建上次未能提交的增量：**完整公開hs4來源保留原生CX並行群組，接到有實作依據的受限TQEC事件時間軸。** 原作者driver／enumeration-SA／criticality／mapping位置／path primitives不變，沿用[15行observer patch](../patches/wisq-native-trace-v1.patch)；不改reward。

## 為何要做這個增量

原生2個SCMR slots只計CX路由，不包含來源的20個H與完整讀出。現在可從同一來源看到每個gate的事件時間、X/Z牆型、實際編譯slice、中間sites及完整data／ancilla保留區間，再判斷原生搜尋究竟應改善哪一種時間。單純改step名稱或給L-turn加常數不能完成這個連結。

![完整來源的原生slots與實體時間軸](figures/native_hs4_timeline_2026-12-02.png)

本輪是原生順序與**canonical backend path**的受限銜接，不是任意原生路徑的FT lowering。原生orientation／position state與路徑真正綁定、identity patch rotation／movement協議，以及time-aware搜尋收益，仍是後續門檻。Logical H是非平凡邏輯gate，不等於只改邊界方向的identity patch rotation。

## 固定來源、原碼與環境

| 項目 | 固定值 |
|---|---|
| 研究起點 | `5697de16e528d5d1dc98dc4e40a68adbd687b95b`，clone後乾淨，保留全部前輪結果 |
| 原生wisq | `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`，隔離worktree只套既有observer patch |
| 公開來源 | QASMBench `hs4_n4`，revision `357b942396d5c2b7cbc1c229c585a6ef5ccaebac` |
| source SHA256 | `f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63` |
| 完整來源 | 32操作：20H、4X、4CX、4terminal measurements；4原始classical outputs與DAG保留 |
| 原始檔 | [完整QASM](../benchmarks/public_2026-11-02/qasmbench/hs4_n4.qasm) |
| 固定資源 | 11×11 block board；data位置(0,0)、(3,3)、(6,6)、(9,9)，全程保留；沒有magic factory，因來源不含T |
| 搜尋 | 原生enumeration-SA與criticality，seed1、既有state-seeded hooks、原無cap參數；不是新的同CPU比較 |
| TQEC | `50fa2210597632a79bd266b56a5fb8d9b00747bb`，d3／k1，temporal height `2k−1` |
| 環境 | Python3.12.14、完整`requirements-lock.txt`，逐項版本及TQEC direct-url commit核對 |
| 群組政策 | 原生同時CX群組原樣保留；完整中間envelope不合法就拒絕，不偷偷序列化 |

本機預設Python已更新為3.12.16，因此另安裝3.12.14並重建venv，沒有放寬前輪環境檢查。該環境差異在研究執行前發現，未產生額外research route／compile。

這是已看過的development來源。實際編譯分母為事前選定的1份完整來源，不能說全部7份公開QASM或含T來源已通過。其他公開來源、含T／feedback／magic-state供應與校正的完整支援分母及原方法對照保留，不刪gate或抽kernel代替。

## 不同時間欄位的實際對應

| 指標 | 本輪結果 | 定義 |
|---|---:|---|
| SCMR routing time steps | 2 | 原生同時CX群組 |
| physical H layers | 7 | 全部20個logical H分層 |
| physical CX layers | 2 | 每層2個CX，保留原生群組 |
| template blocks-z | 27 | 本固定profile的9個stage各3 block-z |
| compiler z slices | 28 | 實際top-level子樹，含末端slice |
| Stim TICK | 636 | 直接計數完整編譯電路 |
| emitted moments | 637 | 相鄰TICK分隔的moments |
| actual physical sites | 620 | 完整電路座標表與逐slice實際使用sites均保留 |
| data lifetime | 2548 patch·Stim-moments | 4patch各存活637moments |
| logical protected idle | 560 patch·Stim-moments | 完整存活減相應source gate／共同讀出active區間；非QEC rounds |
| logical-H牆型交換 | 20 | 從實際graph的ZXCube牆型與temporal-H pipe讀回 |
| actual cubes／pipes | 136／136 | 保存完整graph、全部中間footprint |
| ancilla cube-slice reservations | 24 | 非data座標的實際cube逐slice保留區間；不是合併後lifetime interval數 |
| LS模型τ、QEC rounds、固定ns | null | 未驗證換算 |
| identity patch rotations／data movements | null | 尚未實作，不填0冒充驗證不存在 |

本profile雖讓H和CX stage同為3 block-z，實際compiler輸出H stage70 moments、CX stage63 moments，末端共同readout21 moments：**7×70+2×63+21=637**。28個z slices中有21個寬21 moments、7個含temporal-H的slice寬28 moments。這是固定d3/k1編譯的輸出觀察，不是通用gate duration或已校準reward。

| stage | source IDs | emitted moments，左閉右開 |
|---|---|---|
| H | 0,1,2,3 | [0,70) |
| H | 6,7 | [70,140) |
| CX／native slot0 | 8,9 | [140,203) |
| H | 10,11,14,16 | [203,273) |
| H | 15,17 | [273,343) |
| H | 18,19 | [343,413) |
| CX／native slot1 | 20,21 | [413,476) |
| H | 22,23,24,26 | [476,546) |
| H | 25,27 | [546,616) |
| 全部terminal readout | 28,29,30,31 | [616,637) |

4個X保留在source ledger，以精確Pauli frame處理並核對原輸出符號；不是刪除X。Terminal量測在共同末端進行，source-ready時間另存，全部量測與classical依賴逐事件檢查。這裡的slice ownership是明列的時間帳慣例；不把其中70/63/21當可無條件跨電路重用的校準表。

## 原生與backend路徑的差異可見

原生CX groups為routed IDs `[0,1]`及`[3,2]`；對應source IDs `[8,9]`及`[21,20]`。同層內backend按source ID確定性排序，不改同時執行群組。

| native slot | control／target orientation | 原生control／target-neighbor vector | backend control／target-neighbor vector |
|---|---|---|---|
| 0 | 1／0 | (0,+1)／(-1,0) | (+1,0)／(-1,0) |
| 1 | 0／1 | (0,+1)／(-1,0) | (0,+1)／(0,-1) |

Adapter逐群組檢查原生path與backend完整canonical footprint的聯集：同board、避開其他live data、同時群組全部envelopes互不重疊。原生raw path、canonical兩臂、完整聯集、端點vector及orientation均保存。未用canonical path冒充原生path，亦沒有因此裁掉更好的原候選。下一步必須讓原生state／path本身理解方向，才可開始原生time-aware政策比較。

## 可重現的觀測與輸出資格驗證

`observe_compiler_slices`只讀取pinned TQEC top-level z children輸出的Stim chunks，複製資料並在finally恢復原方法。全域QUBIT_COORDS加28份原始slice及層間TICK重組後，與整份physical circuit精確相等。檔案內同時保留完整graph、H pipe／牆型、中間sites、data完整memory與idle區間、ancilla逐cube-slice保留區間。

新ideal與11/02既有完整hs4 parallel-spacing3電路精確相等，連結其完整Z rank4、4個conjugate-X generator circuits及distance3資格。這是同一完整physical circuit的既有資格重用；沒有重新編譯noisy電路或把舊noisy counts當新結果。

本輪另核對16種signed輸入的4個原始classical outputs、完整detector flows及4個末端physical fault probes。`Stim has_all_flows(unsigned=False)`文件說明使用256個內部隨機測試，單次false-accept界為2^-256；本研究驗證共20個batched calls。它不是對噪聲解碼的Monte Carlo，沒有呼叫sampler，但也不把此API說成無條件確定性證明。既有完整來源與qualified ideal的byte／tableau對應另作精確檢查。

Stim flow API忽略noise。依前次教訓，末端`X_ERROR(1)`先轉成真實X Pauli gate才驗證；非unit probability及其他noise channel拒絕。測試直接證明忽略noise的原始API行為及修正後probe可見，不將noise flow檢查當錯誤率估計。

## 前次環境失敗與本輪分帳

[12/01交接紀錄](updates/2026-12-01-native-ft-timeline-checkpoint-blocked.md)保留原樣。12/02起始工作區已被維護清理，重新clone遠端；未找到相應檔案備份。前次code、raw ZIP、圖與log無法恢復，不能重造其bytes、hash或elapsed times。

本輪從固定遠端重新實作，profile明列v2／reconstruction，所有新run放`results/native_ft_timeline_2026-12-02`。原生schedule與canonical ideal再次相同，並不表示找回前次plan／raw snapshot：新plan帶native slot來源，新profile與程式hash獨立。前次24／20的ancilla計數也不混用：本輪報24份原始cube-slice reservations；前次文字的20是合併interval定義，沒有raw可供重新核對。

| 呼叫帳 | 12/01歷史觀察、raw遺失 | 12/02新run、raw隨本次提交 |
|---|---:|---:|
| research native routes | 2 | 1 |
| research physical compilations | 2 | 1 |
| new noisy compilations | 0 | 0 |
| new shots | 0 | 0 |

本輪研究main為一個事前固定source／seed／profile，沒有額外調參或救seed。完整suite中的physical／p=0軟體回歸另屬測試，與上述research呼叫分帳。**0 new shots；counts、CI、新noisy／DEM hashes=null，μ=0。**

獨立routing、scorer-inclusive、search-other、lowering、physical compile、timeline verification與flow verification秒數見[實測timing](../results/native_ft_timeline_2026-12-02/timing.json)。Scorer含在routing內，不能再加總；native-only record的compile=0只描述路由函式，不能冒充整個pipeline未編譯。這些是單次qualification，不是同CPU效能優勢。

Routing／lowering／physical compile完成後，完整flow驗證與既有套件回歸部分重疊；其validation wall time不作獨立效能基準。另有一次軟體診斷只查4個輸出flows（約0.047秒），不列入main的20個batched calls，也不當新研究來源／shots。完整detector驗證的高成本不應混到scheduler compile收益。

## 原始文獻、重疊與尚未比較

本輪重新開啟下列固定版本原文及pinned compiler原碼：

| 原始來源 | 與本輪有關的既有方法 | 未完成／不可推論 |
|---|---|---|
| [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，§2.1、§4.3／Algorithms2–3（p.13–15） | 原來已有方向端口、路由順序搜尋與criticality；原SCMR以同時群組計time step | 本輪成功重新取得完整38頁PDF並核對該章；不是新boundary-aware方法或原論文全部效能重現 |
| [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)，§II-B、§III-C | patch rotation／操作時間、方向感知與loose scheduling已有先例 | 尚未執行其artifact或做同來源／資源／預算比較 |
| [Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3)，rules／surface-code實作 | tile時間是leading-order帳，1時間單位與d cycles非精確等號 | 不能把原生slot／每bend／本次TICK直接當τ或QEC round |
| [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)，§2.4、§3.5 | Lookahead與3D方向時間路由已有先例 | 本輪未推進該原方法共同域控制，不冒充完整重現 |
| [TQEC graph compiler](https://github.com/tqec/tqec/blob/50fa2210597632a79bd266b56a5fb8d9b00747bb/src/tqec/compile/graph.py)、[LayerNode](https://github.com/tqec/tqec/blob/50fa2210597632a79bd266b56a5fb8d9b00747bb/src/tqec/compile/tree/node.py) | 實際H／CX、composition、slice結構及physical compilation | TQEC原作者工作；本組新增adapter／observer／ledger／驗證，不重新歸屬為新協議 |

其餘SPARO、Synchronization、Demand-Driven Routing Space、CircLS／Patchwork、observable／decoder-aware原方法差異與artifact未確認項保留於[既有文獻門檻](RELATED_WORK_2026-11-16_GATE_ZH.md)。廣義方向／時間感知、lookahead及Pauli傳播均不是本輪首創主張。沒有以查無文獻、改名或測試數量代替新穎性證明。

## 重現與下一步

[結果入口、測試與SHA](../results/native_ft_timeline_2026-12-02/README_ZH.md)列出完整指令。建議用`verify_native_ft_timeline.py`：核對完整raw／code／archive hashes、重建plan／ledger／graph／walls／slices，核對與已資格化ideal電路精確相等；只做一次signed baseline flow檢查，再以標準F2 Clifford Pauli傳播同時追蹤4個signed-input X及4個末端physical X probe，驗證全部detectors零flip、完整observables flip masks及16種原classical outputs。重播只讀已宣告的H／CX／CZ／R／RX／M／MX profile，遇到其他gate、noise或classical control拒絕，不忽略它們。

此重播利用已知Clifford Pauli線性關係縮短軟體驗證時間，不是新排程方法或新的Pauli傳播貢獻。Baseline API單次false-accept界仍為2^-256；probe差分的F2傳播為確定性。Main原來的20次完整flow檢查仍保留，`run_native_ft_timeline.py verify`也保留較慢的逐輸入完整重播入口。兩入口均**不新routing、不新physical compile、不新shots**。Cold setup先restore既有封存raw再跑tests，避免缺檔被誤判程式錯誤。

下一步為原生orientation／position state與path真正綁定、實際rotation／movement支持及完整footprint合法性；之後才凍結一個有機制的time-aware增量與公平CPU／候選pool對照。保留全部原合法並行候選、無cap、原方法／One48／Two48／Author+Two的既有分界與所有勝平負，不換seed救弱訊號。未見家族評估事前凍結；L-turn仍只作幾何診斷。未宣稱新scheduler、FT makespan改善或decoded-circuit any-error改善；已交簡報及secondary DEM／讀出線不變。
