# 原生 DASCOT 接入 backend 的 identity move-rotation 與實際成本

日期：2026-12-05（Asia/Taipei）。本輪補上原生時間模型的一個必要狀態差別：**邏輯作用保持 I，但 physical X/Z 邊界方向改變**。先前 source H 會同時改變邏輯作用與方向；先前 pure-I transfer 則維持方向。現在以固定 TQEC 的既有 `move_rotation` 原語，將邊界轉向與對角位置轉移接進完整公開來源及後續原生 CX／H／四個原始讀出。

這是 backend 操作、native state 與時間帳的整合資格，不是新的 patch protocol、reward 或 movement selector。它會改變 XY，因此**不是原地 rotation**。原無移動636TICK基準、舊全部結果、原作者／One48／Two48對照、組員分支與簡報均保留；沒有重調 hs4 的 weights／seeds 尋找收益。

## 為何本輪先補操作門檻

重新 clone 後，研究分支與遠端起點皆 `c9ec2d0028569c7cc4da3099c5a07a657faf5b67`，工作區乾淨。Python3.12.16／固定59個`==`依賴及 TQEC commit核對，先前27份archives全部還原。

固定 QASMBench `357b942396d5c2b7cbc1c229c585a6ef5ccaebac` 做完整 primary small-source intake：42份、38可解析／4解析拒絕，7份只有 H／X／CX／measure／barrier alphabet。這不是7份完整backend通過。BB84有中途／重複量測，QRNG沒有CX；Deutsch／LPN／兩位元Grover的CX共享qubit或僅一個；cat／GHZ來源不是獨立Bell家族，hs4原有兩個CXfronts已達下界。未找到可立即接入目前**完整讀出支援域**且有足夠競爭的新增家族。Medium source的先前初篩與所有保守development exposure另列；未讀取或開封reserved Qiskit held-out family。

[42份原始路徑／hash／完整gate counts／拒絕原因](../results/native_reorientation_2026-12-05/public_screen.json)及[重播程式](../results/native_reorientation_2026-12-05/screen_public.py)保存分母。含T、feedback、partial-readout／不確定Z輸出或新basis域仍需實作，沒有刪 gate、換 S、抽 kernel 或稱作完整新benchmark。因此本輪採納「補已有backend依據的操作支援」這個必要增量，**不以篩選表取代實際完整電路資格**；新競爭家族／公平預算門檻仍未完成。

## 原作者提供什麼，本輪改什麼

| 元件 | 沿用／新增 |
|---|---|
| 原生 DASCOT | wisq `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`，隔離working copy；既有observer＋orientation patch不增加。原driver／enumeration-SA／criticality／Dijkstra保留，原unit-time hs4 schedule hash再次重現 |
| 公開完整來源 | QASMBench hs4，source SHA256 `f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63`；全部32操作＝20H＋4X＋4CX＋4measure，DAG／classical output IDs全留，已看過的development來源 |
| backend 原語 | TQEC `50fa2210597632a79bd266b56a5fb8d9b00747bb` 的 [`gallery/move_rotation.py`](https://github.com/tqec/tqec/blob/50fa2210597632a79bd266b56a5fb8d9b00747bb/src/tqec/gallery/move_rotation.py)，檔案SHA256 `4606fc113d8f3011375c30451b7034f3ee77dbef9488326e462828240dc18e33`；cube／pipe／composition／physical compiler皆屬TQEC工作 |
| 新native state | [native_reorientation.py](../native_reorientation.py)：source logical orientation、compiler orientation delta、physical port orientation分開；固定一次 I move-rotation 更新 mapping與physical端口，後續CX按新端口重新routing。來源frame只隨真正source H／X／CX更新 |
| 原語成本修正 | [native_reorientation_compact.py](../native_reorientation_compact.py)：僅移除額外的 degree2、直線、non-H output memory；原生兩block-z gallery幾何獨立核對。拒絕刪除任何source operation、ancilla、H pipe或非memory slice |
| 完整lowering／驗證 | 動態XY、完整data trajectories／ancilla cubes與pipes、全部emitted slices、source/classical predecessors；已知Pauli／tableau／phase／signed-flow與宣告fault-set證書，非新decoder或風險成本 |

固定 board11×11、初始 data `(0,0),(3,3),(6,6),(9,9)`，沒有factory。原生兩組各兩個parallel CX保留，沒有cap或serial fallback。Compiler操作在source CX8／9後、20／21前，q0 `(0,0)→(1,1)`、physical orientation `0→1`，其餘data保持原位與方向；logical action是I。當時source logical orientations仍`[0,1,0,1]`，physical變為`[1,1,0,1]`；完整source執行後physical是`[0,1,1,1]`。保持全部20條source logical-H pipes，轉向本身沒有新增logical H。

## 原生兩block-z 與額外memory控制

TQEC gallery原語從z0到z2。以X/Z color dual、必要時交換空間XY，可得到本輪的兩個方向版本；[逐cube／pipe相等核對](../results/native_reorientation_2026-12-05/gallery_provenance.json)證明，先建立的三block-z版本其實是**gallery原語＋一block-z output memory**。這段額外memory不應被當成轉向本身不可避免的成本。

三block控制保留完整五個basis結果；再事前凍結兩block版本的程式、模型、完整basis、精確graphs及停止規則，另做五次完整physical compile。刪除padding前逐slice證明只有四個live-data degree2 straight non-H memory cubes；同時保存全部其他cubes／pipes、原paths與並行來源groups。四條完整data worldlines都接續，source H、CX、readout及其依賴完全不減。這是釐清backend成本，不是調weight／seed救排程，也不能把相對自行padded控制的縮時說成超越原DASCOT。

兩block版本的native前後mapping／physical orientation與三block完全相同；原criticality不讀duration，所以重播並核對原生輸入state後**exact reuse兩份native records**，0新routing／候選評估。原paths／schedule hash不改。State replay／lowering單獨計時，reuse不當成免費的新搜尋或公平CPU證據。

第一次兩block續接在任何physical compile之前，因tuple pairs與JSON list pairs的Python比較拒絕。封存原程式／protocol／journal／failure；只改用canonical JSON比對同一語義state並新增回歸測試，沒有改graph／paths／source／basis／seed。該停止批次為0新routing／compile／phase／fault scans。之後重新凍結才執行。

全部operation clocks取自實際編譯：SCMR time steps、H layers、template blocks-z、Stim TICK、emitted moments與wall seconds各自列欄。LS τ／QEC rounds／ns皆null，未將gallery block-z、Litinski clock、code cycles或TICK互換。Intermediate bulk `XXZ` 的非矩形boundary不硬套一個矩形orientation bit；全部中間geometry與physical emitted circuit保留。

## 實測：完整coded circuit、幾何與時間

| 量 | 原無移動（保留） | Gallery原生兩block | Gallery＋一block memory控制 |
|---|---:|---:|---:|
| 原來源operations／outputs | 32／4 | 32／4 | 32／4 |
| SCMR time steps／parallel CX groups | 2／2、2 | 2／2、2 | 2／2、2 |
| source H layers／logical-H pipes | 7／20 | 7／20 | 7／20 |
| template blocks-z | 27 | 29 | 30 |
| Stim TICK／emitted moments | 636／637 | 678／679 | 699／700 |
| 追加compiler operation（emitted moments） | 0 | 42 | 63（含21 memory） |
| graph cubes／pipes | 136／136 | 144／144 | 148／148 |
| physical-site catalogue union | 618 | 588 | 588 |
| data lifetime（patch·moments） | 2548 | 2716 | 2800 |
| protected idle（patch·moments） | 560 | 686 | 749 |
| LS τ／QEC rounds／ns | null | null | null |

![同完整來源的實際emitted clocks](../figures/native_reorientation_2026-12-05.svg)

圖中的橘色是compiler I move-rotation，黑色刻痕是virtual-X epochs（同時刻合併顯示，四個source X都保留）。橫軸是actual emitted-moment boundary；每份circuit的TICK數比總moments少1。完整每來源ID、quantum／classical predecessor、data worldline／idle／ancilla footprint、observable records及physical sites均在raw，不只保存聚合圖。

兩block操作在block-z `[18,20]`／moments `[413,455)`；source CX20／21保留並行，接著在 `[455,518)`，後續H layers在 `[518,588)`、`[588,658)`，原四個readouts在 `[658,679)`。三block控制的compiler event則為 `[413,476)`，後續CX在 `[476,539)`。新增42或63是這份backend實際emit的clock，不是套文獻常數。

每個版本五個完整basis cases均保留四個observables，通過完整source tableau／frame／phase、16組signed inputs、四個位置probes與原始classical outputs。Stim signed-baseline checks每call false-accept bound為`2^-256`；已知F2 probe傳播另列，不稱通用形式證明。Fault support與前次一致：全部local gate／prep Paulis、two-qubit全15種、每個measurement report flip，以及全部TICK／declared sites的X/Y/Z。三block每件 **1,438,960** 個fault channels，兩block每件 **1,397,212** 個；全部weight1／2未偵測邏輯被排除，四個observables各有forward-replayed weight3 witness，故宣告basis／局部fault set的距離皆3。不是arbitrary-input／任意硬體噪聲的通用FT定理，沒有DEM或decoder風險估計。

CX20的ancilla path從原 `[11,12,13,14,25]` 變成 `[13,14,25]`；contact bends從2變1，其餘三條路徑／bends不變。定義是包含data接觸邊的完整Manhattan XY路徑之連續axis切換次數，與compiler data-patch move-rotation分開。此CX的actual stage仍為3block-z／63moments，整體因新增轉向操作反而比原基準多42；這不足以設定「每彎固定時間」，也沒有證明bend特徵在所有域都無用。保留幾何診斷，不加L-turn reward。

五個basis對照的兩block相對padded控制 W／T／L＝5／0／0，相對原無移動＝0／0／5；**它們是同一已看過來源的資格bases，不是五個獨立應用的統計證據**。Physical-site union少30不等同板容量或峰值硬體節省，固定board沒有縮小。本例原並行候選仍最好，原時間改善研究不以此冒充成功。

## 採納、計時與下一門檻

採納已有backend依據的move-rotation與source／physical orientation分離介面，後續若使用該操作，以已核對的**原生兩block profile**計帳；三block只保留為明示含padding的控制。此資格限固定支援域／這個完整來源；一般連續移動、其他位置衝突、原地rotation、T／feedback／magic-state及供應／校正模型仍需實作。μ維持0，沒有新的selector預設啟用，也不調hs4 seed／weights救收益。

主研究合計2次native routes（含原unit-time hash檢查）、10次不同ideal physical compilations、10個full-phase qualifications、10次structural scans；兩block reuse的是原生records，**五個physical compiles全是新做**。停止compact批次0新route／compile／phase／scan，原程式／traceback保留。Routing／scorer／front-state、state replay／lowering／graph、physical compile／timeline、phase／structural各自持久化；[全部計時](../results/native_reorientation_compact_2026-12-05/execution_accounting.json)保留每次elapsed。Padded研究期間有軟體preflight，並非exclusive-core CPU benchmark；same native參數或evaluation units不稱同CPU。後續完整suite／replay在主研究計時結束後才執行。

[time profiles／canonical hashes](../results/native_reorientation_compact_2026-12-05/time_profiles.json)、source／plan／schedule／graphs／ideal hashes、兩次freeze與固定basis均可追溯。研究noise／decoder／noisy／DEM hashes、counts／CI均null；calibration／Monte Carlo／decode秒數0，**0 new research shots**。既有軟體p=0／deterministic fixtures的sampler另帳，不當研究取樣或新noisy pilot。

下一步不再新增hs4動作變體：先解除完整公開競爭來源所需的readout／未量測state或必要gate支援缺口，固定真正獨立的來源家族與development／held-out，再以共同layout／資源／事前search及CPU預算比較。無移動、無cap、更好的合法並行候選與原方法對照都保留；同pool的score消融另列。未找到可抵銷實際操作成本的來源時，停止相應策略，不用新seed或名字維持收益敘事。Secondary DEM／readout-sensitive等待線維持封存，不製作PPT／Appendix、不聯絡他人。

## 原文、版本、重疊與未確認

| 固定原始來源 | 與本輪直接重疊／界線 |
|---|---|
| [DASCOT arXiv:2311.18042v3](https://arxiv.org/html/2311.18042v3)，2025-04-28，§2.1；wisq97c12a5 | 原有端口方向、互斥paths、dependency routing及並行time steps；本輪只接可演化physical state／已知backend操作，不重命名成新DASCOT方法 |
| [O3LS arXiv:2604.15099v1](https://arxiv.org/html/2604.15099v1)，2026-04-16，§III-C／Alg.2、§IV-A | 已有動態patch操作、連通性與低time-overhead tie-break，rotation分解已有先例。其protocol slices與本輪block-z未驗證等價；未重現其artifact／公平資源效能，LER的layer累加不是本輪完整decoded-any-error結果 |
| [Litinski arXiv:1808.02892v3](https://arxiv.org/html/1808.02892v3)，2019-02-03，tile規則與Appendix A | patch deformation／corner movement／moving boundaries已知；τ與code cycles只粗略對應。本輪使用TQEC原語與實際emitted circuit，不將「兩block」當Litinski兩τ或兩QEC rounds |
| [Hamada等 arXiv:2401.15829v6](https://arxiv.org/html/2401.15829v6)，2026-04-06，§3.3／Thm.1、§3.5 | 3D paths／kink條件與lookahead已有先例；本輪原CNOT first-turn lift保留，data move-rotation不是給CNOT XY bends加常數 |
| TQEC50fa221 `gallery/move_rotation.py` | 真正的原語作者來源。逐cube／pipe證明同原語的color-dual／XY對稱及可選memory；新增工作是native state、完整來源／time／geometry資格與成本分帳，不是發明該原語 |

2026-12-05重新開啟上述版本、相關方法／clock段落及固定原碼；GitHub connector核對TQEC gallery blob `e0e112abed4bea9020ae1a17941551fb38ceff74`與本地固定依賴內容一致。沒有完成所有相關方法的artifact效能比較，不能將未確認或搜尋缺漏當首創。其餘SPARO／Synchronization／Demand-Driven Routing Space／CircLS／Patchwork／observable-aware原矩陣及未確認項維持保留。

`logical_orientations`欄位是source H-parity帳，並非完整多qubit Clifford state；真正作用另由tableau／Pauli frame／phase資格驗證。完整physical資格限本次初始physical0→1；physical1→0僅通過軟體gallery幾何／identity flows。Memory contraction也僅資格化這份unconditional profile，未將conditioned／feedback graph當一般化pass支援。

發布檢查：**344 tests passed（342.44秒）**；五份compact完整獨立重播全通過（285.787秒），另五份padded geometry／timeline-only replay通過。研究含重播共15個phase calls／15次structural scans，padded geometry replay不虛增為phase／scan。軟體fixture另外549sample calls、17,812份p=0／確定性樣本，0 stochastic-noise test shots；研究 **0 new shots**。30archives／4192檔還原核對一致，原125份frozen runtime及27舊archives保留。見[驗證帳](../results/native_reorientation_compact_2026-12-05/verification.json)、[完整raw／CLI／freeze入口](../results/native_reorientation_compact_2026-12-05/README_ZH.md)。
