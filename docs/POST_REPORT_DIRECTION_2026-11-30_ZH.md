# 11/30報告後方向：原生DASCOT與可驗證的容錯時間成本

**12/15 後續　[遠端 T 與隨機供應](../reviews/peer_supply_2026-12-15/README_ZH.md)**。優先驗證同步聯合量測的端口、校正與工廠時序。196 次開發編譯中沒有製備成功後等取用的現象，暫停針對舊 9 步阻塞調整評分。逐格搬運保留為助教表的一種實作，兩模型都不直接換算 QEC 或 Stim TICK。

**12/15　[混合前驅與通道等待](updates/2026-12-15-native-mixed-supply.md)**。原作者 3_17_13 在助教模型 120 → 115 步，qec_en 維持 33。第 49 步開始製備時，造成 9 步等待的第 57 步路線尚未選定。先驗證能否事前辨識風險，避免引用已存的未來路徑。

**12/14　[完整 Simon 的工廠啟動時機](updates/2026-12-14-native-supply-overlap.md)**。固定 native criticality、版圖、候選及路徑，在唯一直接 CNOT 前驅開始時製備，138 → 122 TA 步。保留為開發候選。下一步在其他完整開發來源核對適用條件、共用工廠衝突與原基準，實體供應及校正時間另驗。

**12/13原生reward／CPU後續：**[完整Simon同CPU上限控制](../results/native_reward_cpu_2026-12-13/README_ZH.md)直接比較原criticality與原gates_routed，原driver／enumeration-SA／path／資源不改，每compile固定1CPU秒接受上限與final process_time檢查，非相同CPU實耗。三次各138／142 TA步，wall med0.028972／0.028189s；原native完整bytes重現舊無CPU cap基準。22共同state的rawpool一致，time127先做q3短path卻使criticalq0多等2步且transport多2步，finalCX晚4；兩者bend42／32皆同，不支持此pair的L-turn權重。完整source／六outputs／resource graph通過，493tests、0newshots、μ0。兩次實作修復raw及全部凍結結果保留，最新reader_v2不重跑方法；必要其餘原方法／physicalT／held-out gate仍待完成。

**12/13 CCX後續增量：**[完整Simon24→56事件與原生TA時間](../results/ta_ccx_2026-12-13/README_ZH.md)新增標準CCX宏展開，保留2CCX的全部T/T†、6wires（含q5spectator）／6outputs，沿用原mapping／driver／兩個既有TA patches。138 TA steps／compile0.025684197s；完整64×64source作用、64joint output effects與原macro DAG通過，事後observed-demand DAG精確重建138、所有starts無gap。6多tuple池中只有2處不同gate subsets，不把排列當競爭或36界差當收益；不啟用新selector。舊TA2/7保留，exactCCX extension1/7，完整TA聯集3/7；physical3/10與T未升格。0newshots、μ0，held-out sealed。

**12/13增量：**[完整終端Pauli回授／原生編碼component](../results/native_terminal_feedback_2026-12-13/README_ZH.md)保留qec_sm原11→14事件／3guards／5outputs，完整32個POVM effects涵蓋任意輸入；原生量子component 4slots／12block-z／272TICK，兩個Z/X基底各declared-basis d3。編譯23.198579s按階段分帳；classical latency未知，完整hybrid makespan保持null。這是已知Pauli frame的完整來源支援，不是新scorer／縮時收益，舊physical3/10、TA2/7不改寫。停止局部selector規則、全部舊結果及held-out gate保留，下一步仍是必要完整protocol／controller timing與原定公平公開比較。0newshots、μ0。

日期：2026-11-30（Asia/Taipei）。本次報告已結束。以下依使用者最新轉述的教授、助教回饋調整後續研究；舊簡報、同學修改、完整來源與全部凍結結果保留，不自動重做簡報。

## 新的主問題

**12/12事前供應／原生續排pilot：**[完整來源與三selector控制](../results/native_ready_group_2026-12-12/README_ZH.md)以當前state clone原生後續路由，不讀已存未來paths或end-times；每pool完整保留原候選，預測當下source-ready群全部啟動後的最晚完成。三模式都支付shadow計算，事前固定2future decisions／64future clock steps（計算預算，非硬體cap）、30CPU s／300wall s、原16-data11×11／20cold factories／同mapping／seed1各一次。native120／bound reference122／ready群124步；每run18fork／10future decisions／22future orders／72額外path calls，無截斷。time37群完成52→48確實對上，但critical CX40→42與下一批magic42→44晚2步，後段再晚2步；局部時間仍是錯置目標。採納前推、state／RNG隔離與可查成本，停止此ready群selector及舊bound，不加seed／horizon／權重／L-turn救結果。原兩控制完整timeline bytes對上，三完整source／U3⊗I13／資源與54prefix只讀重播通過；5完整routes（含2unit controls）、0mapping／physical／MC／decode／newshots，μ0。後續回完整physical gate／protocol、必要原法同CPU／完整公開來源門檻，不再堆局部proxy；這不是所有time-aware方法無效的結論。所有舊code/raw／同學／showcase／簡報與held-out保持。

**12/11完整事件圖與供應機制：**[五份完整plan的critical-path證書](../results/ta_event_graph_2026-12-11/README_ZH.md)直接沿用原executable_subset及TA demand／launch，逐Commit重建ready次序、單次magic供應／全部source與租用／data lifetime，74個已存候選逐state合法。原作者source DAG即使事後知道完整path spans仍錯排72／70，加實際magic關聯78／76，再納入已觀察demand readiness才精確對上120／122，全部actor無未解釋gap；qec_en33、完整S†兩案96也精確重建。首同池分歧後的q2 span9→11使匯合23→25；時間14的selector已把另一已存order的31補到25，故不是把兩決策全部差異單歸因一選擇。這是post-hoc已發生policy／固定lease order的機制證書，不是通用下界、預測scorer或新合法完整排程。採納此能力；原bound selector維持停止，不能只補距離／L-turn權重救結果。0新mapping／routing／compile／MC／decode／newshots，μ0；原TA／physical分母及held-out不變。下一修訂須有事前供應就緒與相依匯合預測及額外CPU帳，否則停止候選。

**12/10完整原作者來源／同池score結果：**[3_17_13完整16-wire與時間selector](../results/native_time_pool_2026-12-10/README_ZH.md)補齊13個spectators全生命週期，保留全部36操作／原無讀出語義。固定原作者16-data square-sparse11×11、20cold factory sites、一次原mapping／seed1；原生列舉-SA／criticality／Dijkstra及兩份patch不改。Opt-in post-search hook只選原搜尋實際試過的全部候選，兩控制均shadow計分；各51trials，首分歧同池下界59→51，但最終原生120、selector122 TA步。Move72→60／資源量較少但protected idle1766→1810，未改善。完整U3⊗I13、事件／footprint／lifetime／pool重播與445tests通過，原碼／patch-off完整hash對上；5routes／1mapping／0physical／0newshots／μ0。採納完整模型來源與工具，停止此來源／此selector的seed、權重或layout救結果；先有future資源衝突的可驗證解釋才另凍結修訂。共同300s上限不等於同CPU或同全域pool；含T physical／fair CPU／新家族held-out門檻仍保留，不接續DEM線。單批code/raw集中一目錄，三個導覽頁維護而不增生平行指南。

**12/09同學T-gate新增內容核對：**[固定peer9e2e9a0審查](../reviews/peer_t_2026-12-09/README_ZH.md)在主線環境重編譯兩份62／90TICK、109physical qubit indices電路，逐byte對上；主線certify與完整catalog精確重現30990／41801fault channels、指定basis／local-Pauli support距離3。採納這些幾何／visual／證書為元件成果並提供報告可用段落。T注入主張不採納：一般ZXCube的magic label不提供非Cliffordresource，兩graph無ports／測量分支連線，第二圖增加Hadamard而非S，現有fault profile又排除magic-state faults。先補真|A>／完整process與兩branch校正／classical依賴，再做相應fault資格與完整含T來源；不以此提升physical3／10、改TA表或重開DEM／noisy線。2重編譯／2主scan＋2獨立重播scans、0newshots、μ0；同學原分支與已交簡報保留。

**12/09後續完整來源增量：**[完整S†公開benchmark與停止門檻](../results/ta_complete_2026-12-09/README_ZH.md)直接沿用助教TA成本compiler與原生patch，保留error_correctiond3_n5的119原操作／5讀出。Compact／SquareSparse原mapping與資源各固定，全部原碼／patch-off hashes對上；兩完整TA timelines同96＝source-DAG下界，兩S†1與其他qubit CX重疊，原並行pair未刪。10signed generators與全部32joint輸出機率精確相同，獨立raw clock重播通過。6研究native routes／0physical／0newshots／μ0。採納完整S†模型來源支持；停止此來源seed／權重／L-turn／selector調參，下一步仍是真資源競爭的完整來源／必要protocol gate及固定CPU預算。這不提升舊physical3／10分母，不改舊runtime/raw／同學／簡報。最新只讀reader依publication commit核對舊manifest的可編輯導航頁，研究code/data仍查current hashes，舊manifest／code不改寫。

**12/09 最新使用者／助教指定成本優先：**依新表實作 [TA tile 成本模式](../results/ta_cost_2026-12-09/README_ZH.md)：CNOT2、T/T†1且需 magic-state 鄰接、準備10、S/S†1且Z邊空位、H0交換XZ、Move1、Rotate3連續占位、Commit1推進時鐘、Pauli/init/measure/release0。以此作本輪指定抽象模型，不要求先完成舊 TQEC profile 才能測新表，也不將其冒充 physical coded implementation。原生 driver／enumeration-SA／criticality／Dijkstra沿用，完整qec_en30操作／5讀出得33 time steps、compile0.008977s；舊含T physical拒絕與門檻保留。例行回覆依使用者要求只呈現time step與compile time，細節、0 new shots及測試存於同一結果目錄。下一步先在此固定profile驗證必要動作／完整來源，不增加DEM或noise成本。

**12/07主線增量：**[完整graph-state的原生幾何與時間下界](NATIVE_GRAPHSTATE_2026-12-07_ZH.md)保留13原操作／4輸出，以21個完整CZ/H/CX/readout events連回原macro DAG。三個預先固定native-order controls保留兩份資格化幾何：ancilla path faces60→44、總bends20皆同，makespan699TICK／700moments皆達固定profile下界。18新ideal compiles／18phase／16scans與27records獨立exact重播通過；rank0原四輸出16字串各1/16，另外八bases完整驗證全部X/Z generators，距離只對nonempty basis限定為3。初次394tests＋8focused checks、冷啟動407tests通過；v1在compile前停止及2route exact reuse保留，總4新native routes。採納完整CZ／rank0 readout支援與資源較少候選，停止此4q來源的縮時／L-turn／seed調參。下一步先要求完整來源有backend時間slack／不同合法makespan，或補必要gate支援，再凍結family／resources／search-CPU budget。研究0newshots／μ0，τ／QEC／ns／terminal classical latency null；held-out與secondary封存，舊結果／組員／簡報保留。

**12/06完整來源／讀出增量：**[完整公開LPN的原生FT時間與五位元隨機讀出](NATIVE_LPN_READOUT_2026-12-06_ZH.md)保留16原操作／5輸出／逆向CX與兩個CX-inactive data qubits全生命週期。七boundary circuits覆蓋全部10source generators並通過相位／位置及declared-basis局部fault distance3；只有original_z是原應用，其完整五輸出32signed inputs×32characters=1024精確檢查通過，理想00000／10110各1/2，不把rank4相關式冒充五輸出error basis。皆426TICK／427moments／18block-z，完整record依賴保留，terminal classical wall latency／τ／QEC／nsnull。385tests與七案獨立完整replay通過，2native routes／7new ideal compiles／0研究shots，μ0。採納完整random-readout／reverse-CX支援；LPN兩CX共target沒有真競爭，不作scheduler收益。來源已見且GHZ-like，development固定，reserved held-out不開封。下一步仍是真競爭完整公開來源／必要gate支援及family／resource／search-CPU凍結，不回去調hs4動作或LPN singleton。原結果／組員／簡報／secondary封存皆保留。

**12/05操作成本增量：**[backend identity move-rotation與完整source時間](NATIVE_REORIENTATION_2026-12-05_ZH.md)已分開source H-parity／compiler delta／physical X-Z state；固定TQEC gallery既有原語使q0(0,0)→(1,1)、physical0→1而logicalI，後續原生CX／H／4輸出保留。三block含一段memory控制699TICK；依gallery原生兩block另凍結五basis全compile為678TICK，原無移動636仍更好。全部十件source／phase／probe與局部fault-set距離3通過，344tests／五份compact完整replay／五份padded geometry-only replay通過。採納受限操作與成本介面，不採納為排程收益；停止hs4新增動作變體／weights／seeds。2native routes／10unique compiles／0研究shots，compact的tuple/JSON比較停止批次完整封存且0compile；μ0，τ／QEC／ns null。42-source intake非新benchmark覆蓋，競爭公開家族／完整readout或必要gate支援／fair CPU budgets仍是下一門檻；held-out不開封，secondary線不續開。

**12/04原生位置增量：**[中途移動後的完整來源 CX／H](NATIVE_MOVING_FRONT_2026-12-04_ZH.md)把 q0 `(0,0)→(1,0)` 的純 I-transfer 接在兩個原生 fronts 之間，原 native patch／搜尋不變，後續 path 由新 mapping 重新選出；兩組並行 CX 不拆。五個完整 basis 的來源／相位／位置與局部故障距離3通過。皆699TICK，比保留的無移動636TICK多63；四條路徑 contact bends 都2，停止在此來源調 movement／L-turn／seed。採納動態 state／完整 physical 銜接能力，未採納為較好排程。原 unit-time hash 重現；全輪2routes／5ideal compiles，v1帳本漏 QUBIT_COORDS 的停止 runtime／raw保留，v2只修帳並 exact reuse。Python3.12.16及原依賴明列，不改舊3.12.14紀錄。下一門檻為完整backend且有真競爭的公開來源／家族split／公平CPU預算；identity rotation／T／feedback／τ／QEC／ns未完成。μ=0、0 new research shots，軟體回歸與獨立重播另帳；不開secondary noisy／DEM線。

**12/03操作資格增量：**[完整來源末端I位置轉移](NATIVE_IDENTITY_MOVE_2026-12-03_ZH.md)在原完整hs4的source unitaries後／全部讀出前，以backend支持的相容方向移動q0並加入等長hold；十件完整basis circuits保留32操作／4輸出，來源／相位／位置probe及宣告局部故障集合距離3通過。320測試通過，十次新ideal compiles總帳與原兩次失敗／中斷批次、exact reuse保留。Hold／move皆699TICK，原636TICK不刪，五個protocol pairs0／5／0；不是時間收益、online移動或CX+free-move。九次舊純編譯計時因中斷未保存，journal含I/O分開列，不能補作公平CPU比較。下一步將移動接到後續真實來源gate與原生位置／佔用state，再進競爭公開家族與預算凍結。Identity rotation／τ／QEC／ns與T／feedback仍待支援；0newshots、μ=0。

**12/03幾何資格增量：**[actual-native-XY結構故障距離](NATIVE_FAULT_DISTANCE_2026-12-03_ZH.md)在固定完整五份ideal／basis circuits、完整4-observable basis與明確局部Pauli故障集合下，各枚舉1,370,956通道；排除所有weight1／2未偵測邏輯翻轉，全部4 observables有獨立重播的weight3 witness，故此profile距離3。310測試及5份replay通過；未改原source／plan／paths／ideal及舊null metadata。0新route／compile／noise／DEM／sampler／shots，μ=0，636TICK持平。下一步補backend支持的identity rotation／movement及操作時間，之後才進競爭公開來源與公平預算比較；不是通用FT／decoder改善主張。

**12/02後續增量：**[原生方向state與實際XY接線](NATIVE_PORT_STATE_2026-12-02_ZH.md)以15additions／2deletions的小patch接入原driver端點選擇，保留搜尋／criticality／Dijkstra；2個default完整records對上舊paths／counters／RNG。完整hs4原生XY不再換canonical，5份ideal／相位／probe驗證通過，main仍636TICK，沒有makespan改善訊號；nominald3、未量測fault distance及未支持identity rotation／movement明列。提交前中斷後已找回相同117runtime／167raw／ZIP，無新route／compile，恢復軟體驗證另列。下一步補protocol／distance資格與可支持操作時間，再進競爭公開來源與公平time-aware比較，不加任意turn權重或新DEM成本。0newshots、μ=0。

**12/02增量：**[完整公開hs4的原生群組／FT時間軸](NATIVE_FT_TIMELINE_2026-12-02_ZH.md)已重新實作、執行並保存完整raw：32操作／4輸出、2原生slots、7H layers、27block-z、636TICK；20logical-H牆型交換、完整data lifetime及實際中間graph／slice可重播。1新route／1physical compile，282既有回歸＋10新測試通過，0newshots。12/01未提交raw已因環境清理遺失，其2route／2compile歷史帳保留，不冒充本輪原始資料。這輪保留native群組但分開記錄canonical backend path，下一門檻是原生orientation／position state與實際path綁定；identity patch rotation／movement、τ／QEC換算與time-aware收益仍待驗證。μ=0，secondary DEM／讀出線不續開。

**以原生DASCOT為基底，在固定layout／可用資源與編譯預算下，納入有實作依據的X／Z邊界狀態及patch操作時間，能否降低完整電路的容錯執行makespan？**

先把原方法、改動與時間模型對齊，再測效果。既有Two48合成深度改善、公開電路順序搜尋收益保留為原SCMR抽象下的實測成果；新增的容錯時間收益與方法新意都是待驗證假說。讀出／DEM線作次要封存研究，原校準／held-out門檻保留，不再由例行工作自動接續該線。

**同日實作進度：**[原生observer的15行patch與契約](NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md)已通過三模式各84組完整排程／搜尋counts／RNG等價性，共252研究routing executions。接下來從這個trace接同來源FT事件時間模型，不再重做原生等價批次。本文末尾0次routing指本文件較早的方向／算術重播交付；後續新執行量見該增量紀錄，兩者分帳。

## 回饋與採納

| 回饋來源 | 本次理解 | 採納後的具體工作 |
|---|---|---|
| 教授手寫：新意在哪、R1數字解釋、原碼改動與排程如何產生 | 目前展示沒有把實際電路、數值、搜尋與程式差異連起來 | 以原source／DAG／候選ID／路徑解釋一個決策；逐項列出作者沿用內容與本組改動，不以方法名稱或評估budget冒充新意 |
| 使用者補充教授標註第4頁電路「非tolerant QC」 | 普通邏輯gate圖只能交代輸入，不能代表已完成容錯實作 | 顯示同一完整來源從邏輯電路到編碼／lattice-surgery事件與時間軸的對應；必要的magic-state注入、量測／校正及依賴須保留 |
| 助教：要看到time step與X／Z邊界方向，並展示patch操作圖 | 需要具體時間模型，不能只把step改名 | 分別保存SCMR slots及有協議依據的patch操作起訖；指出哪些旋轉／移動可以並行、哪些是前置依賴 |
| 助教：建議從DASCOT原碼改 | 主方法應可直接對照原作者driver、搜尋與路徑，不另建搜尋後混稱原作者改良 | 在隔離的pinned wisq working copy產生可review的小patch與diff；先證明原始模式重現，再接時間擴充 |
| 同學：可加L-turn懲罰（非強制） | 可記錄為幾何特徵，目前沒有「每個彎固定增加容錯時間」的證據 | 暫不加入預設reward；先驗證與實際rotation／movement／時間的關係，再決定是否值得消融 |

照片部分筆跡不清，本表整理可辨認的主題及使用者明確轉述，不將不確定筆跡當成教授的逐字指示。不同新版頁序可能不同；「第4頁」保留使用者的指稱，不重排舊deck來對齊。

## 邏輯輸入圖與容錯執行是不同交付

普通H／CX／T電路可以作為DASCOT的完整輸入。它本身不展示surface-code編碼、ancilla佔用、syndrome保護或magic-state／校正流程，因此不能單靠該圖聲稱已完成容錯電路。

原作者隨附3_17_13來源包含17CX、8T、6TDG、4H、1X，共36操作；當前原目標評估保留全部source trace，其中31個CX/T/TDG進入SCMR路由。這是完整邏輯來源的抽象路由評估，尚不是這36操作的完整容錯physical lowering。其他BV／Grover的物理資格化不能替代此含T來源的支援證明。

後續至少要能列出以下對應，才交付同一來源的容錯執行示範：

1. 原始gate／測量／classical dependencies與source IDs。
2. 各logical qubits的編碼patch、初始basis、X／Z邊界及方向狀態。
3. 每個gate對應的合法lattice-surgery／注入／量測／校正協議，含中間ancilla與magic-state供應假設。
4. 各事件的start/end、完整footprint及存活期，原始classical outputs或完整unitary目標的驗證。
5. 若宣稱完整physical實作，再提供相應ideal作用、fault response與distance等驗證。若進一步比較錯誤率，仍須完整noise／decoder／observable與事前取樣凍結。

不能刪掉T、把T換成S、只畫理想gate或把特定parity當全輸出來完成此對應。可先用完整公開Clifford來源通過第一個支援門檻，但含T的原定來源仍列支援分母及後續要求。

## time step不能只改標籤

本次重新讀取的原始來源：

- [DASCOT，arXiv2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，§2.1、§3、§4.3。其time step是安排同時可執行、路徑vertex-disjoint之gate的SCMR slot。原論文已有time-step用語；現有`len(timesteps)`正是在這個抽象下計數。
- [O3LS，arXiv2604.15099v1](https://arxiv.org/pdf/2604.15099v1)，§II-B、Fig.3。使用者附上的patch圖對應此Fig.3：初始化標0、擴張／移動範例標1、所示patch rotation流程累積至3、邊界相容的multi-patch measurement標1。這是該協議／模型的時間帳，不是所有backend通用常數。
- [Litinski，arXiv1808.02892v3](https://arxiv.org/pdf/1808.02892v3)，開頭rules與p.3、Fig.10／AppendixA。tile-model的一個時間單位約對應d個code cycles，屬隨distance增長的leading-order帳，原文明示不是精確等號；標0也不表示物理延遲必然為零。

這次核對用來釐清附圖與時間單位，沒有完成新方法的新穎性證明或重現O3LS效能。Hamada、SPARO、Synchronization、Demand-Driven Routing Space、CircLS／Patchwork及observable／decoder-aware方法的既有版本／重疊／未確認項，仍見[原文差異門檻](RELATED_WORK_2026-11-16_GATE_ZH.md)及歷史計畫；時間／方向感知與lookahead本身均不能當成首創。

| 欄位 | 定義與政策 |
|---|---|
| `scmr_routing_time_steps` | 完整原生schedule的抽象slots，與既有結果一致 |
| `ls_makespan_tau` | 經驗證patch事件圖的完成時間；τ的操作協議、零成本政策及資源假設要先固定 |
| `h_layers`／`template_blocks_z` | 既有lowering/template模型的個別計數，不能直接當SCMR slots、τ或QEC rounds |
| `rotation_events`／`movement_events` | 實際發生的patch狀態變化及中間footprint，不從路徑形狀猜測 |
| `qec_rounds` | 僅在相應code-distance／協議轉換驗證後填值，否則null |
| `stim_ticks` | 實際compiled circuit的TICK；不能直接由SCMR slot數或τ推算 |
| `compile_wall_seconds` | Classical搜尋／編譯時間，與量子執行makespan分開；routing／scorer／lowering另計 |

完成時間要由事件依賴及資源衝突算出，不把所有操作duration無條件相加。旋轉和測量若有先後依賴，才序列累積；互不衝突的patch操作應保留並行，不靠串行限制製造收益。

## X／Z邊界與L-turn的精確界線

Pinned wisq為`97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`。`sarouting.py::route_gate`已從control的vertical neighbor找至target的horizontal neighbor，並移除被佔用頂點後做Dijkstra；這已包含固定方向的端口約束。不能把該既有約束重新命名為我們新增的boundary-aware routing。

原DASCOT §2.1明示CNOT連線至少有一個bend。這是**ancilla路徑的幾何轉彎**。Patch rotation則改變data patch邊界朝向並需要相應變形／空間／時間；兩者不是一一對應。Litinski的任意形狀ancilla測量規則，也不能推出「每多一個彎就多一個τ」。

因此本次採納的是**先保留L-turn診斷欄位**。若之後要成為成本，必須固定清楚是ancilla內部彎，或包含data端點的完整路徑彎；排除重複計入端口／旋轉／長度成本；並在相同layout與完整協議上測試其額外解釋能力。若實際duration不隨bend數改變，就不把它放進物理時間項。純幾何heuristic若另作消融，也須明確標示及計入搜尋成本。

## 已完成的釐清：74、61、62從哪來

`explain_report_scores.py`直接抽取pinned作者的純函式`build_crit_dict_fast`，重播既有固定16候選案例；不改scheduler、不重新routing／physical compile／取樣。每個criticality是包含本gate的最長下游相依鏈長，與時間、機率及bend數分開。

| 量 | 固定One候選 | 固定Two候選 |
|---|---|---|
| 當前選擇 | g3,g8,g12,g13,g14,g15,g19,g23 | g23,g20,g3,g8,g13,g12,g14,g15 |
| R1 | 10+10+6×9=74 | 10+10+6×9=74 |
| 下一front一次criticality-first試排 | 5×9+2×8=61 | 6×9+8=62 |
| R2 | 74+61=135 | 74+62=136 |
| 已封存完整SCMR time steps | 16 | 15 |
| 當前完整contact-path幾何bend數 | 28 | 26 |

兩候選在同一狀態、同16個orders中比較。它們都已是合法排程；lookahead改的是偏好，不是讓原先非法的衝突變合法。上表28／26僅為本次重算的幾何診斷，沒有驗證相應rotation數或容錯時間，不能據此採納L-turn懲罰。這也不是直接Author＋Two結果；後者既有弱訊號仍保持原研究判定。

## 接下來只走一條主線

1. **原生基準及可見diff。** 以固定wisq建立隔離working copy與小patch，保留driver／列舉／SA／mapping／路徑原語。新增trace先不改決策，原始unit-time profile必須重現既有Author schedule hashes；完整列出`route_gate`、`best_realizable_set_found`、`sim_anneal_route`與架構狀態的改動。不能把另一套bounded candidate generator的收益混歸原碼改動。
2. **容錯操作模型及同來源示例。** 選有完整backend／協議支援的公開來源，固定initial orientation、可用空間、操作duration及中間footprint。輸出實際事件時間軸；無支援的gate明確列管，不靠加常數或L-turn權重補數字。
3. **接回原生搜尋。** 在同一state／legality／時間模型中比較原reward與一個有明確動機的time-aware增量。方向／位置會演化時必須進入state，而非事後只對舊paths加分。動態rotation還可能改變後續可行路徑，需重新檢查時空合法性。
4. **完整比較。** 保留無cap原方法、更好的合法並行候選、原定完整public workloads與全部勝平負。先凍結共同來源／mapping／seeds、CPU或可計數工作預算、停止規則及消融；同候選pool的score消融另列，evaluation units不當CPU毫秒。
5. **採納或停止。** 以完整FT makespan、資源及classical成本判定；若該支援域方向／時間皆無差異，先報無訊號及模型邊界，不調權重救結果。L-turn或Adaptive Lookahead只有在前述機制與成本帳清楚後才評估，不因已出現在提案就視為完成方法。

錯誤率研究不是此階段的主軸；歷史完整composition、noise／decoder、校準／held-out與完整any-error門檻繼續保留。通用scheduler μ=0，不因建立時間模型自動啟用風險項。

本次交付為方向修訂、原文／原碼釐清及固定資料的算術／幾何重播：**0 new shots、0新routing executions、0 physical compilations**。沒有宣稱本次已完成time-aware scheduler、容錯lowering或新的效能實驗。
