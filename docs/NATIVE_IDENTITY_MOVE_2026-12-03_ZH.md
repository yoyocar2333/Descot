# 完整來源中的受限邏輯狀態位置轉移

日期：2026-12-03（Asia/Taipei）。接續[原生actual-XY距離資格](NATIVE_FAULT_DISTANCE_2026-12-03_ZH.md)，本輪把一個 **保持邏輯作用為 I、改變輸出位置** 的 backend 原語，接入同一份完整公開 hs4 電路。原生 DASCOT 的 mapping、路徑、搜尋、seed 及 32 個來源操作保留；新增操作在全部來源 unitary 完成後、全部原始終端讀出前執行。

這個增量的用途是補足「位置 state 改變時，來源、physical 輸出與時間軸仍能對齊」的實作門檻。它不是新的移動協議，也尚未把移動接回原生搜尋決策。原始 636 TICK 無額外移動基準完整保留。

## 實作與來源界線

| 元件 | 沿用／本輪新增 |
|---|---|
| 原生 DASCOT／wisq | 固定 `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`；沿用前次完整來源 orientation patch、driver／enumeration-SA／mapping／Dijkstra 與凍結 paths；本輪沒有再路由 |
| 完整來源 | QASMBench `357b942396d5c2b7cbc1c229c585a6ef5ccaebac` 的 hs4；20 H、4 X、4 CX、4 原始 measurements 全保留，X 仍以已驗證 frame 實作 |
| TQEC | 固定 `50fa2210597632a79bd266b56a5fb8d9b00747bb`；原作者提供 cube／pipe、composition、correlation surfaces 及 physical compiler |
| 本輪 adapter | [native_identity_move.py](../native_identity_move.py) 只新增受限 I-transfer／匹配 hold、輸入／輸出分開的位置綁定、完整來源與實際 slice 時間軸及資格銜接 |
| 執行與重播 | [run_native_identity_move.py](../run_native_identity_move.py) 先凍結 10 cases，再逐件編譯／驗證／記帳；verify 不重新 routing 或 compile |

固定初始 data XY 為 `(0,0),(3,3),(6,6),(9,9)`，backend board 為 11×11 block coordinates。來源執行完畢四個方向皆為 1（bulk wall kind `XZZ`）。本輪只移動 q0：`(0,0) → (0,1)`，其餘 data 留原位；輸出 basis 不變。這是宣告的 backend 資源域，未聲稱對應已製造裝置或固定 ns。沒有 factory／magic-state 消耗，因來源全為所支援 Clifford 域；含 T／feedback 的原定支援分母及拒絕狀態不變。

I-transfer 的局部路徑為 `(old,0) → (old,1) → (new,1) → (new,2) → (new,3)`。同時保留其餘三個 data 的三 block-z memory；hold 控制讓四個 data 全部在原位保持同長度。每一中間 cube／pipe 均進入 graph，並檢查板界、目的地與 live data 衝突。沒有額外 cap、刪除原並行候選或替代來源 gate。

空間 pipe 的牆型要求限制可實作方向：`ZXZ` 支持本原語的 +X，`XZZ` 支持 +Y。軟體預檢曾以 `XZZ` 嘗試 +X，TQEC 拒絕不相容 wall；**該嘗試 0 physical compile**，不是失敗後換 seed／路徑救效能。兩種合法方向在軟體 geometry／XX、ZZ generator 測試中檢查，完整 physical 資格限本次 q0／+Y／d=3 域。

## 事前凍結與完整語意資格

[protocol](../results/native_identity_move_2026-12-03/protocol.json)／[freeze](../results/native_identity_move_2026-12-03/freeze.json) 固定程式、lock、backend files、來源／plan／原路徑、完整 basis、graph hashes、初始 layout、3 block-z protocol stage、k=1／`LinearFunction(2,-1)`、measurement rescheduling 與停止規則。五種 basis 是原 4-Z 輸出加四個 conjugate-X generator 資格，每種先 hold 再 move，共 10 件。它們都屬**同一個已看過的 development 來源家族**，不是五個新 workload 或 held-out。

每件驗證包括：

- I-transfer／hold piece 的全部八個單-qubit XX／ZZ external generators；零額外 logical-H pipe，完整來源仍為 20 個 logical H。
- 完整來源 tableau、X frame 與相位；所有 baseline detector／observable signed flows。後者沿用 Stim API 的每 call `2^-256` false-accept bound，沒有改稱確定性定理。
- 將初始 patch 與**新位置的末端 patch** 分開綁定，精確 F2 傳播全部 16 signed input combinations 及四個末端邏輯 probe；原 Z case 對回全部四個原始 classical outputs。這是已知 Pauli 傳播驗證，不是新成本函式。
- 全部來源 IDs／quantum 與 classical predecessors、四個完整 data lifetimes、移動 worldline、中間 cubes／pipes、實際 emitted slices 與全部 physical-site catalogue。Compiler I-transfer 另列無 source ID 的事件，沒有冒充來源 gate。
- 沿用[局部故障集合](../results/native_fault_distance_2026-12-03/fault_support.json)：每個 gate／prep 的 Pauli（兩 qubit 保留全部 15 種）、每個 measurement report flip、全部 TICK／declared sites 的 Pauli。完整 signature collision 排除 weight1／2，再獨立向前重播四個 observable 的 weight3 witnesses。證書範圍是固定 basis／fault support，不是任意輸入與任意硬體故障的通用 FT 定理。

不支援 T、feedback、其他來源 gate、任意方向／距離連移或 identity rotation 時明確拒絕／列未實作；不刪除、不換 S、不只抽 kernel。沒有 noisy circuit、DEM、decoder、Monte Carlo 或新 scorer。

## 實測、計時與判定

### 已保存的第一次停止與修正

v1 固定十件，但在第二件 `move_original_z` 的末端 probe 綁定停止：hold 已完成距離資格；兩份 physical circuits 均編譯成功。原驗證器看到目的地整組 data sites 曾在 **moment475／instruction4645** 作 ancilla 量測，及在 **moment699／instruction6462** 作末端 data 讀出，因此正確拒絕「不唯一」，沒有忽略錯誤繼續八件。原 protocol／freeze、122 份當時程式與 tests／lock、71 份 raw、journal 與 traceback 全保留。

診斷只讀取上述凍結 ideal 與 compiler slices，未新增 compile。修正將此受限 terminal-readout profile 的 probe 綁定到**最後 emitted moment**，同時仍要求全部四個完整 final data groups 各唯一出現。新增 reused-XY ancilla 先量測、再轉為 data 的軟體回歸測試，防止重犯。這不擴張到 mid-circuit readout／feedback 支援。

v2 重新凍結此**驗證器修正**、全部原 graph hashes 及舊批次每份檔案 hash；逐 byte 重用兩份既成 ideal／meta／slices，原計畫新編譯其餘八件（中斷前實際七件，見下一節）。沒有更換 source／layout／原生 route／protocol geometry／basis／fault support／seed／候選；v1 不改寫成成功。階段呼叫與耗時分帳：第一批兩次 compile／兩次 signed-baseline calls（後者含一次之後停止）、一次 distance scan；v2 的 compile 與重用另記。原始失敗 runtime 可由 capsule 重建，不以目前修正版假裝當時已通過。

### 連線中斷與逐件續接

v2 在 8 件完成資格、9 件完成編譯時連線中止，原程序不存在；最後一個 hold 的 qualification 只有 start，完成狀態未知。原計畫八次新 compile **實際完成七次**，不冒充整批完成；460 份檔案（含 122 份凍結 runtime／330 份 raw）另行封存。v3 事前固定相同 graph／模型與未修改的三個資格核心檔，重用九份 exact circuits 及八份已完成證書，只補兩件資格與最後一次 compile。現在每件完成即寫 `completed_cases.json`／`case_timing.json`；沒有重編既成電路或更換候選。

**本輪合計恰為 10 次新 ideal physical compilations，對應十份不同完整 circuits；0 新 native routes／search／noise／DEM／sampler／shots。** 三批 journal 計有 13 次 full-qualification starts：11 次完整通過、1 次在 signed baseline 通過後因 v1 邊界綁定拒絕、1 次中斷而未知；獨立重播另列。完成 11 次 structural scans（v1 的 hold 與 v2 的重做 hold 均計入），沒有把 exact reuse 再算成新 scan。

第一、二批的 `perf_counter` 累積值在停止／中斷前未保存，因此其 **9 次 compile 的純 compile elapsed 值不可恢復**；保留 journal UTC 起訖，該區間含 artifacts I/O，不能當純 compile CPU 或公平預算證據。v3 的 [timing](../results/native_identity_move_2026-12-03/timing.json) 分開保存 lowering／timeline／compile／phase／distance counter；唯一新 compile 為 **19.2912 秒**，兩次新 phase 為 43.3152／44.8572 秒、distance 為 2.96185／3.29390 秒。0 表示沒有新呼叫、用了 immutable reuse；非表示舊編譯免費。其他階段完整 journal 帳見 [execution accounting](../results/native_identity_move_2026-12-03/execution_accounting.json)。後續公平 CPU 實驗須先補逐階段持久化，不能拿本次恢復資料補做同 CPU 結論。

### 十件完整結果

十件皆保留全部 32 source operations／4 原 outputs，完整 basis／相位／位置 probe 通過。各 hold 枚舉 **1,501,870** fault channels（201,588 gate／prep、4,336 report、1,295,946 TICK-site）；各 move 為 **1,503,862**（203,532、4,384、1,295,946）。全部排除 weight1／2 未偵測邏輯，四個 observables 各有獨立向前重播的 weight3 witness，故各自宣告 basis／fault set 下距離精確為 3。

| 完整 circuit 指標（五種 basis 均相同） | 原無額外操作基準 | 匹配 hold | q0 I-transfer |
|---|---:|---:|---:|
| SCMR routing time steps | 2 | 2 | 2 |
| H layers／實際 logical-H pipes | 7／20 | 7／20 | 7／20 |
| Template blocks-z／實際 slices | 27／28 | 30／31 | 30／31 |
| Stim TICK／emitted moments | 636／637 | 699／700 | 699／700 |
| Declared physical-site catalogue | 618 | 618 | 618 |
| Graph cubes／pipes | 136／136 | 148／148 | 149／149 |
| Data lifetime，patch·moments | 2548 | 2800 | 2800 |
| Protected logical idle，patch·moments | 560 | 812 | 749 |
| I-transfer 操作／q0 最終 XY | 0／(0,0) | 0／(0,0) | 1／(0,1) |
| LS τ／QEC rounds／ns／identity rotation | null | null | null |

原 native routes 及全部 parallel／uncapped controls 不變。新增 compiler stage 佔 **block-z27→30、moment616→679（63 moments）**；原始 terminal readout 延至 moment679→700，final data measurement 在 moment699。Hold 與 move 在五個同來源 protocol pairs 的 makespan W／T／L 為 **0／5／0**；兩者相對原 636 TICK 基準均多 63 TICK（約 9.91%）。所以本輪完成受限 I-transfer 資格，**沒有完整電路時間改善訊號**，不將 hold 當成取代較好基準的理由，也未完成一般 scheduler／同 CPU／held-out 比較。

Idle 差 63 是本事件定義把 q0 的完整 transfer stage 分類為 active、其餘三個 data 繼續受保護等待；不代表實際少了 63 次 noisy idle faults 或 decoded error 降低。全部 physical operations／syndrome measurements 與全站點 TICK faults 都保留。每個 physical site 的實際出現與操作仍可從 slices／ideal 重播；catalogue 不等於瞬時 active-qubit peak。

**發布驗證完成：**Python3.12.14／原固定59項依賴，完整suite **320 passed（266.88秒）**；十件獨立 graph／slice／source／phase／position／fault-catalogue replay全部通過（476.912秒）。後兩項於主研究計時結束後並行執行，elapsed不作方法效能比較。各新增10次signed-baseline calls／10次structural scans，0新route／compile／noise／DEM／shots；加上原批次，研究structural scans共21次。25個archives及3322份檔案還原核對通過；119個前次frozen runtime／167個native raw／21個舊archives hashes不變。完整logs及[verification](../results/native_identity_move_2026-12-03/verification.json)保留。測試啟動器曾因缺少`/usr/bin/time`在執行tests前exit127，改用固定Python的`perf_counter` wrapper後完成；原啟動失敗log亦保存，不計為研究實驗。

完整十件資料、canonical ideal hashes 及 source／plan hashes 見 [summary](../results/native_identity_move_2026-12-03/summary.json)；[artifact hashes](../results/native_identity_move_2026-12-03/artifact_hashes.json) 是含檔尾 newline 的檔案 hash，與 summary 的 `str(circuit)` canonical hash 分開。確定性衍生的 [time profile](../results/native_identity_move_2026-12-03/time_profile.json) 全取自凍結 protocol，hash 為 `421a68c20e04f4737a089326cf4cecccd6ee4fa274882a5c81ba4dfd2e0e3403`，沒有事後新增時間選擇。Source SHA256=`f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63`；plan=`4f05002ac2b7c01cd4dae99b5702c3581ec88db123a72cdf46f0b0347dfd314b`。Noisy／DEM hashes、counts／CI 均 null。

SCMR time steps、H layers、template block-z、emitted moments、Stim TICK 與 classical wall seconds 分列。`ls_makespan_tau`、QEC rounds、ns、identity rotation 維持 null；本輪某段恰好有固定 emitted 長度，也不能推出通用 block-z→τ／QEC 換算。完整電路完成時間才是品質指標；compiler stage、source readout 與全部 data lifetime 均保留。

## 原文版本、方法重疊與尚未確認

| 原始來源／版本 | 本輪採用的依據／重疊 | 未確認／不轉用的主張 |
|---|---|---|
| [DASCOT 2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，§2.1、§4.3 | 原 SCMR slot、端點約束及 enumeration-SA；原生基準與小 patch 已於前次重現 | 本輪未改 reward；移動未進原生 online state／搜尋 |
| [Hamada 等 2401.15829v6](https://arxiv.org/html/2401.15829v6)，§3.5.4、§4.3 | look-ahead BFS／Dijkstra projection、3D kink 合法性與時間方向已有先例；本輪重新核對原文 | 未在這份 I-transfer 共同域重現原法；已知路徑 lift 與 Pauli 代數不當本組首創，也不將 code beat 換成本 backend 的 TICK |
| [Litinski 1808.02892v3](https://arxiv.org/html/1808.02892v3)，Appendix A／Fig.40c | 已有擴張／縮短 patch 邊界來轉移狀態的協議；移動不是新意 | 本輪用 TQEC degree-2 I-wire 的實際 compiler，未聲稱與其每一物理步逐項等同；τ 約 d cycles 不是精確等號 |
| [O3LS 2604.15099v1](https://arxiv.org/html/2604.15099v1)，§II-B／Fig.3、§III-C | 已知 orientation／rotation／movement 時間與 loose scheduling | 未重現其 artifact／效能；不直接套用圖中的 1 或 3 time steps |
| [Herzog 等 2512.04169v1](https://arxiv.org/html/2512.04169v1)，§3／§4 | 已有 CNOT 中 teleportation、movable logical qubits 及 lookahead | 主要 proof-of-concept 為 color code；本輪 pure I-transfer 不等於 CX+free-move，也沒有重現其方法效能 |
| TQEC 固定 revision（上表） | 開放原語、composition／compiler 是第三方成果 | 我們新增完整來源與位置／時間／資格驗證銜接，不以重新命名當作協議創新 |

Hamada、SPARO、Synchronization、Demand-Driven Routing Space、CircLS／Patchwork 與 observable／decoder-aware 方法的既有精確版本、artifact 與未確認部分仍見[原文差異門檻](RELATED_WORK_2026-11-16_GATE_ZH.md)。本輪未聲稱重現它們或完成新穎性證明；不把查無文獻當首創。L-turn 不等於 data rotation，沒有每彎懲罰或任意 reward 權重。

下一步在本受限操作資格之上，先接**移動後的下一個真實來源操作**與原生位置／佔用 state；保留 stationary、uncapped 及更好的並行候選。再找具真實競爭排程且完整 backend 支持的公開家族，凍結共同資源／CPU 預算與家族 split 後，才比較 time-aware 政策。純末端搬移本身無法說明後續 routing 收益，不據此啟用權重或重跑弱訊號的 Author+Two。μ=0；secondary noisy／DEM 線維持封存，未見評估尚未開啟。**0 new shots。**
