# 同學plan1202版本審查：保留動態移動原型，先補完整語意與協議

本次依使用者提供的`dev/plan1202/clean`連結審查；真正分支是`dev/plan1202`，`clean`是資料夾。固定同學commit [6e311db](https://github.com/yoyocar2333/Descot/tree/6e311db5b41d98be59c12f4528af4f98a4e22f75/clean)，對照本研究[88a4816](https://github.com/yoyocar2333/Descot/commit/88a48162f329772d6b908ca23d5f57f020e0d406)。同學分支從舊`b1cd784`分出；本次在獨立worktree讀取，沒有更改其已提交檔案、圖或結果。

**判定：採納「移動落點影響後續邊界可達性」的研究動機、事件／位置快照和圖示形式；保留排程器作development原型。現有程式與45%數字先留在其抽象模型範圍，尚不合併成正式容錯時間模型或新穎性結論。** 目前研究主線與全部凍結成果保留。這份原型確實能跑出其表列數字；最有價值的下一步是修好模型與語意，再判斷收益能否留下。

## 已實際重跑的正面證據

Python **3.12.16**、僅使用標準函式庫，無額外依賴。凍結[review protocol](../results/plan1202_peer_review_2026-12-02/protocol.json)後，以原封不動的同學程式執行10來源×4模式×5次＝**200次抽象scheduler重播**。全部40種組合的ticks均重現，五次除wall time外的完整schedule／snapshots結構一致；所有「parser留下的routable IDs」均恰好完成一次。這不是200個獨立workloads，也沒有證明被parser省略部分的語意。

| 抽象模型來源 | Fixed Parallel | Pure lookahead | Lookahead＋Free Move |
|---|---:|---:|---:|
| spec36，3q | 57 | 57 | 21 |
| bell_n4，經省略後 | 16 | 16 | 7 |
| hs4，未保留讀出 | 8 | 8 | 8 |
| dense_cx_n12 | 36 | 38 | 19 |
| mixed_dense_n16 | 34 | 38 | 25 |
| 10來源總和 | **317** | **322** | **177** |

`(322−177)/322 = 45.03%`算術成立。Free Move組相對Pure為**9勝／1平／0負**，相對Fixed也為9／1／0；Pure相對Fixed只有**1勝／7平／2負**。因此現有證據支持「這套模型加入搬移後更好」，還不能把收益歸因為lookahead本身；缺少greedy＋Free Move對照。

同學提交的毫秒數是五次中位數；其10來源中位數之和為Fixed **57.4251ms**、Pure **178.8040ms**、Free Move **693.3014ms**。後者是Pure的**3.877倍**、Fixed的**12.073倍**。本次重跑相應中位數之和為22.1491／65.4825／246.3544ms，僅作這台環境的重播帳，不與Colab比較速度；實測平台、CPU預算、scorer／routing耗時也尚未公平對齊。小於一秒可能具工程可用性，不能因此推導固定CPU預算下較優。

全部200份原始records／snapshots在[review raw ZIP](../results/plan1202_peer_review_2026-12-02/model_replay_raw.zip)，SHA256 `51c040ad46c2546c70b5c9eeff8579b124f868c5fed778ca9b7204095b03309d`。完整10來源／40組合／五次wall values在[summary](../results/plan1202_peer_review_2026-12-02/summary.json)。圖①清楚分開gate index和排程，圖②的位置前後對照也值得保留；圖上的物理宣稱需先按以下證據修正。

## 影響正式採納的四個核心問題

### 1. 完整來源被靜默縮減

[preprocessor.py L120–137](https://github.com/yoyocar2333/Descot/blob/6e311db5b41d98be59c12f4528af4f98a4e22f75/clean/preprocessor.py#L120)對`measure`、`barrier`及所有不在白名單的gate直接`continue`，也沒有建立classical dependencies。這是確定的實作問題，並非僅缺文獻。

| 隨附公開QASM | 完整來源指令 | parser實際留下 | 省略內容 |
|---|---:|---:|---|
| bell_n4 | 37 | 10 | 7 RX＋6 RY＋8 U3＋2 RZ，共23個gate；另4個量測 |
| hs4_n4 | 32 | 28 | 4個原始輸出量測 |
| cat_state_n4 | 8 | 4 | 4個量測 |
| qec_en_n5 | 30 | 25 | 5個量測 |

計數針對這些檔案中的逐行單指令；一般QASM的整個register展開需另處理。本次另給`rz(pi/4)`與`measure; if(c==1) x`反例：原parser皆不報錯，前者變空電路，後者只剩H。因此不能以bell的7ticks、hs4的8ticks當作完整應用改善。4個隨附公開量測來源皆尚未通過完整語意門檻，分母不能只報已留下的部分。其餘手寫／合成來源也沒有形成獨立held-out家族。

本次提供[最小input guard patch](../patches/peer-plan1202-input-guard-v1.patch)，在**暫存copy**套用並通過[9項針對檢查](../results/plan1202_peer_review_2026-12-02/input_guard_validation.json)：不支援gate、量測、feedback、未實作S frame及錯誤arity會拒絕；spec36仍保留全部36操作。這只修正靜默省略，不新增FT支援，也尚未改動同學分支。正式整合應沿用完整source IR與輸出／classical DAG，讓已支持來源完整進入backend；不支持則保留來源與拒絕原因。

### 2. 邊界、frame與「免費搬移」尚無相應surface-code契約

`H→翻轉req_basis`是可研究的frame表示，但不是任意電路語意已保留的證明。現有scheduler只排CX/T，不輸出完整Clifford frame／末端讀出校正；X、S等只是`zero_tick_gates`中的紀錄。S不是Pauli gate；其共軛可能產生Y，不能只用X/Z布林表示。本次反例中有S／無S得到完全相同routable nodes，scheduler並未消費S audit節點。H／Pauli／T的basis、符號、依賴與末端frame要一起驗證。

[scheduler.py L257–276](https://github.com/yoyocar2333/Descot/blob/6e311db5b41d98be59c12f4528af4f98a4e22f75/clean/scheduler.py#L257)從data中心直接找另一data／factory中心；沒有按實際X/Z端口限制起終方向。`is_dual_exposed`只檢查是否各有一個空的水平／垂直鄰格，並不證明實際選中路徑已接上需要的牆。當前3-tick rotation只記一個data cell，沒有其擴張、corner movement及中間footprint；Free Move則改一個座標，缺少實際XX／ZZ量測、ancilla狀態、byproduct與結果依賴。這些圖層的幾何條件不足以核實容錯協議。

T／TDG每tick可重用magic位置，沒有factory reset／產率／buffer／distillation footprint或條件校正時間契約；可以宣告理想無限供應的抽象控制，但不能把它當已驗證硬體供應。`fixed_parallel`、Pure亦有pure-move escape hatch（L632–656），其「不移動」名稱不是嚴格保證；本次40組合中pure-move count皆為0，這項沒有改變上述ticks。

同學使用的Herzog依據確實存在，但[Herzog et al. 2512.04169v1](https://arxiv.org/html/2512.04169v1)，§3.1／Fig.2、§4.1，已同時提出CNOT＋teleportation與未來k層的sliding-window選樹。其示例採color code，原文明確說surface-code ancilla落點受X/Z不同牆限制；因此要先驗證本backend的surface-code適用域，不能把「4-connected」當成該論文全部protocol條件，也不能把「lookahead選免費搬移」當作新概念。

此外，[Litinski 1808.02892v3](https://arxiv.org/html/1808.02892v3)開頭的surface-code translation明確把tile時間視為leading-order近似，並指出1時間單位與d code cycles並非精確等號。圖上`1 Tick = d code cycles`應改成有來源的模型定義／近似；SCMR slots、LS τ、QEC rounds和Stim TICK維持分欄。現有21模型ticks與主研究636 Stim TICK不可直接比較。

### 3. 目前沒有實作宣稱的conflict gating

[scheduler.py L564–571](https://github.com/yoyocar2333/Descot/blob/6e311db5b41d98be59c12f4528af4f98a4e22f75/clean/scheduler.py#L564)雖算出`collision_detected`，但`should_lookahead`只檢查mode，未使用該flag。`conflict_gated`更直接alias為`2step_plus_freemove`。實際spec36 Free Move組21次lookahead中，**21次皆collision_detected=False**。所以「只在衝突時啟動」與「加一個條件即可不損失ticks並將時間砍半」都不是目前的實測結論。

`_score_multi_step`真正試排step2，step3只數前8個中方向相容的nodes，**未檢查step3是否能共同routing**。名稱為3-step lookahead時應標明這是部分rollout加heuristic。Squared-idle項在同一決策的所有候選中相同，不能分辨候選；計數也未在active後reset，因此不是完整protected idle或連續等待分布。`1e-3`是加權和，並不等同嚴格lexicographic「僅平手時」啟用。

### 4. 合法性保證與成本分析仍需收斂

9q以上的`_corridor_connected`只做局部條件；本次固定反例令原本連通的7×6走廊，被移動q8後分成兩塊，但helper仍回True。反例完整座標已隨raw保存；**不聲稱該特定移動在十例中被選中**。實測n16／n24的某些移動也增加free-space components，但所有parsed operations仍完成；因此不能將fragmentation直接說成已發生deadlock，也不能宣稱此局部規則保證零deadlock。

有些選中的`path∪dst`誘導鄰接圖含cycle，未輸出具體選用的tree edges；此為幾何診斷，不能單憑它斷言不存在某個合法protocol。另有2q輸入可重現`KeyError: 2`，因為≤3q預設layout固定生成3個data位置。應加入position／source qubit集合一致、全部依賴完成、timeout拒絕與事件資源驗證。

Gemini的同階複雜度說明也不能直接採用：每個order會為**每個routed CX**試至多2個搬移落點，額外score數可隨front大小F增加；`cands[:2]`在候選生成與檢查之後才切片。≥9q的helper仍建立所有data集合、迭代data，並非O(1)。實際A*還有path list複製／membership等成本。本次不重推一個未驗證漸近式；先報實際呼叫數、wall／CPU並固定預算。

## 文獻定位需要的更正

| 同學／Gemini說法 | 原始來源核對與處理 |
|---|---|
| Herzog＋lookahead可作核心新意 | 2512.04169v1 §3–4已有此組合。須找更窄的surface-code合法域、budgeted policy或實測差異，現階段不主張首創 |
| MiniFlash執行期No-Move | [2610.30747v1](https://arxiv.org/html/2610.30747v1) §2、§4.1固定virtual assignment／orientation，但physical spacing會隨stage改變，並計movement時間；不能把它概括成完全不移動 |
| CircLS只做單一gadget，沒有高層ordering | 正確paper ID是2608.23819；[固定artifact1501f63 README](https://github.com/John-YuehanZhang/CircLS/blob/1501f632f28e54188e57042abeaf450c3a300870/README.md)已列完整QASM／PPM pipeline、lifetime-aware ordering、mapping及parallel windows。此次PDF取得失敗，未新增paper細節斷言；也沒有重跑其artifact |
| O3LS變換電路，因此不能比較 | [2604.15099v1](https://arxiv.org/html/2604.15099v1)有方向／操作時間及loose scheduling先例。語意等價的編譯變換不構成一概排除baseline的理由；仍應在共同完整來源、資源及metric下對齊，再標示不共支援域 |

原始文獻可支持研究動機；Gemini檔案中的「邏輯無瑕」「物理完全合法」「不損失收益即可砍半」並非可替代程式／protocol驗證的證據。

## 採納範圍與優化順序

1. **先採納可視化與trace形式。** 保留「來源ID→排程事件→位置前後」圖式，從真實完整IR／backend事件產圖。先移除精確QEC換算與未核實的物理保證文字，不改已交簡報。
2. **完成來源與一個protocol閉環。** 套入上述拒絕guard防止新數字基於刪閘；再沿主研究完整IR，選完整支持來源，為一個CX＋Move及相應rotation建構含所有中間footprint、量測／frame／output的協議。先做ideal作用與distance資格，不開noisy pilot。
3. **把合格動作接回原生DASCOT。** 使用既有固定wisq、小patch和方向state，保留原driver／enumeration-SA／path primitives／原合法並行候選與無cap基準；同學Python scheduler繼續作開發對照，不混稱Author直接修改。
4. **補有意義的2×2消融。** horizon1／較長horizon × no-move／move，控制共同layout、硬體資源和完整來源；score消融共享候選pool，方法比較另固定實際CPU或可核對工作預算。必須加greedy＋Move，才能知道lookahead是否值得。原Author、Author＋Two、One48／Two48及原定方法對照保留。
5. **最後才做速度優化。** 讓gating真正在分支上生效、cache state／試排、優先檢查候選會改變的後繼；tie-break採明確tuple。連通性先有正確全域對照，再驗證增量加速。所有已看過十來源僅development；凍結後用來源家族隔離的未見來源評估，無訊號就停，不調權重救21ticks。

本輪已完成獨立重播、可追溯counterexamples、最小input guard及9項針對驗證；**尚未合併同學scheduler、沒有新增rotation／movement FT能力或效能優化結論**。共200次模型重播＋1次預期失敗的2q scheduler probe，0次原生DASCOT routing、0 physical compilations、**0 new shots，μ=0**。所有紀錄獨立保存，不覆蓋同學或既有成果。
