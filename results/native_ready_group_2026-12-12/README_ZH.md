# 事前供應前推：ready群完成更早，完整電路仍較慢

**已把實際magic供應與原生後續路由接入事前評分；完整來源pilot未改善，因此停止此selector。** 它不讀已存未來path／end-time，確實從當前完整state計算；本輪也證明「目前ready群較早完成」仍不是完整makespan的可靠替代目標。原生DASCOT控制與所有較佳候選保留。

| 同一完整source／mapping／資源，seed1，各一次 | time step（TA模型） | compile time（wall seconds） |
|---|---:|---:|
| 原生criticality，亦支付shadow前推 | **120** | **0.127756981** |
| 舊下界selector固定reference，亦支付shadow前推 | 122 | 0.117698649 |
| 新ready群完成時間selector，亦支付shadow前推 | 124 | 0.123165395 |

新候選對原生多4步（+3.33%），development paired勝／平／負為0／0／1。這是單次完整模型實驗，compile數字不是速度統計；三者皆支付額外shadow前推，不能與前批未帶此成本的0.025秒直接算加速／倍率。舊下界只作事前固定的控制重現，原停止判定不變。

## 為何這輪不是換名重試舊下界

前輪[完整事件圖](../ta_event_graph_2026-12-11/README_ZH.md)指出，僅對source DAG加路徑長度仍會錯排；需要知道cold供應何時就緒，以及下一個相依匯合。本輪固定一個新的機制測試：複製**當前**完整clock／factory inventory／pending events／source DAG／XZ／位置／中間租用，先launch當前pool的一個候選，再用原native policy繼續路由，直到當下source-ready群的全部gate均已啟動。其end-times已知後，預測該群最晚完成時間。

原生仍先照criticality完整執行enumeration／SA，當前可選pool是它實際試到的全部非空候選。新選擇點位於[run.py::chooser](run.py)，沿用既有native observer hook；不新增另一套當前candidate generator。前推則真正呼叫原`executable_subset`／`best_realizable_set_found`／`try_order`／`route_gate`，成本全部另列。後續仍用原criticality，不遞迴呼叫新scorer；每個fork離開時恢復實際clock與Python／NumPy RNG。它的條件預測不是最優續排，也不是完整電路makespan預測。

這與舊`projected_bound`放鬆未來factory／path的算術下界不同；與Author＋Two的R1加next-front進度也不同。**Lookahead、方向／時間感知與state rollout已有先例**，本輪不稱新穎方法，One48／Two48獨立order搜尋控制也不混稱本原碼修改。

## 事前凍結與公平範圍

[protocol.json](protocol.json)／[freeze.json](freeze.json)在本批五次完整route前凍結程式、來源、mapping、三模式、seed1／各一次、停止規則與預算。source仍是作者公開`3_17_13`，SHA256 `37b69d5400fe5ee15f651afbbe291eeb418bc982319efe5ace455041ddb4ad87`；完整17CX／8T／6T†／4H／1X共36操作，16個宣告data（13個spectators）全生命週期保留，原無讀出、不補造outputs。16個未用classical bits亦保留來源。來源license／revision見[原provenance](../../benchmarks/original_route_2026-11-30/PROVENANCE.json)。

Mapping直接重用前批原作者mapping結果，故**0新mapping**；原SquareSparse11×11／16data sites／20cold factory sites、TA成本表、準備10與逐鄰Move、理想frame假設皆不變。無資源cap、無free magic、無預先大量準備，沒有刪掉較好並行候選。此來源已見，只是development，held-out不開封。

計算限制為每candidate最多**2次未來native決策／64個未來clock steps**、每完整compile最多**30 CPU seconds**，外層沿用300s wall alarm／10000模型步。前推horizon是**編譯計算預算，不是硬體時間／資源cap**。任何fork未完成時，新ready群selector對整個pool退回原native winner，不刪candidate、不以partial結果評分；兩個reference仍各依自己的固定選擇規則。實際全54fork皆完成、單fork最多1次未來決策、三run皆約0.12 CPU秒，沒有觸及限制；結果不是budget截斷造成。

三模式在各自所到state都支付相同shadow前推政策，這是**每個決策同pool的score消融**。後續state／pool可分歧，不能稱相同全域pool、相同消耗CPU或原方法的同CPU正式benchmark。測試在研究計時結束後才執行；host沒有獨占CPU保證。若完整CPU／wall cap觸發即保存stopped state並拒絕當完整makespan，不換seed補跑。

## 實測工作量、原碼與基準

固定wisq為`97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`。新隔離working copy僅套用既有[trace](../../patches/wisq-native-trace-v1.patch)與[TA patch](../../patches/wisq-native-ta-cost-v1.patch)，原driver、mapping、enumeration／SA／R1、Dijkstra與TA runtime皆未改寫。本組增加的是本目錄的可選selector／clone前推與驗證；不是把另一套router叫做DASCOT。

原碼與patch關閉的完整unit-time controls皆21 SCMR slots，schedule hash `8d023e577722004ad086155730eb437a2e3e48863fd474f2527296a1b899a91e`，全部paths／orders／counts／最終RNG一致。帶shadow的native與舊bound reference的**完整timeline bytes**分別精確等於前批120／122原結果，證明前推沒有偷改實際state／搜尋亂數。新實驗code與原結果都保留。

| 每個完整模式的工作量 | native | bound reference | ready群 |
|---|---:|---:|---:|
| 原當前native order evaluations／route_gate calls（含clock probes） | 51／268 | 51／268 | 51／268 |
| 前推forks／未來native decisions | 18／10 | 18／10 | 18／10 |
| 額外未來order evaluations／route_gate calls | 22／72 | 22／72 | 22／72 |
| 前推不完整／整池fallback | 0／0 | 0／0 | 0／0 |

當前pool ordered gate/path tuples合計各37個，其中18個需要前推；order不同可具有相同幾何，這不是37個新完整applications。五次完整route＝原碼／patch-off各1＋三TA modes各1；另有**54個前推prefix、30次未來native決策、66次未來orders／216次額外path calls**，不能把這些工作藏在「只改reward」之下。完整source評估仍以三份end-to-end輸出為準，prefix不是benchmark替代品。

## 新證據：預測對了局部，選擇目標仍不對

time12原共同pool的三候選，便宜下界59／59／51偏好T(q0)；本輪native續排前推得到ready群完成23／31／31，偏好原native T(q1)。前推值由決策前state算出，沒有讀取後續raw；數值與選擇一併保留。它能排除前輪那個失準選擇，但並不保證整個方法更好。

首個新selector與native分歧在**time37**，兩者前綴與pool相同：

| 同state候選／完整後果 | native winner | ready群winner |
|---|---:|---:|
| 先做的routed gate／source gate | rid8，source10 T†(q2) | rid12，source14 T(q0) |
| 原R1 | 16 | 14 |
| 前推ready群完成／實際該群完成 | 52／52 | **48／48** |
| 下一個關鍵source11 CX開始 | **40** | 42 |
| 後繼source12／13 magic準備開始 | **42** | 44 |
| source15 CX匯合開始 | **55** | 57 |

新selector確實使該群提前4步完成，但犧牲了較critical的q2操作，讓下一條CX／magic供應鏈慢2步。time96又選較早群完成而讓critical CX／下一批供應晚2步，最終120→124。這是完整來源的可查結果，不是把局部群、gadget或routing-depth收益當完整電路改善。

Native與ready群兩run各8個被實際選中的前推，其ready群end-time皆對上實際值；這只是本已見來源的條件續排核對，不是held-out校準。Bound reference在time12的實際下一步改用了不同selector，因此條件native續排預測31與實際25不同，不把policy不同的續排當模型正確／錯誤的普遍證明。逐case比較與完整critical path見[analysis.json](analysis.json)，原fork、全部future trial paths／events在各模式`pool.json.gz`。

## 幾何、等待與獨立計時

| 完整資源量 | native | bound reference | ready群 |
|---|---:|---:|---:|
| data patch·steps／protected idle | 1920／1766 | 1952／1810 | 1984／1832 |
| magic Move事件 | 72 | 60 | 70 |
| 動態租用tile·steps | 1142 | 998 | 1138 |
| 全配置＋中間footprint聯集tile·steps | 5154 | 5094 | 5296 |
| CX path faces／完整contact bends | 105／55 | 105／55 | 127／59 |

全部16data、20factory配置與中間footprint均計入。三者皆14個prepare／17CX／8T／6T†／4H、0 identity Rotate；bend是診斷，不是data rotation，更不給每彎任意time penalty。前兩個新候選都能減少部分Move，卻沒有降低完整時間。

計時在各模式`timing.json`及fork原始記錄：native搜尋、R1／舊bound／新scorer、clock／lowering、CPU／wall分開記。三run新scorer wall分別0.093265254／0.086949913／0.091798329秒；當前native search分別0.009113505／0.008704752／0.008349914秒。新scorer包含clone、未來路由、clock及記帳；其內另量route_gate／R1／model，包含關係不可直接相加。未來route_gate總wall約0.0061–0.0066秒，其餘clone／記帳成本仍屬scorer，不能忽略。Calibration／physical compile／MC／decode皆未執行；舊mapping／I/O／獨立驗證不算compile。單次數字不作編譯速度結論。

SCMR controls21、TA native launch fronts與TA完成時間分欄；LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns轉換皆null。這仍是助教模型，含T物理注入／校正支持沒有升格，physical ideal／noisy／DEM hashes皆null，μ=0。

## 重播、測試與決策

Python3.12.16與固定`requirements-lock.txt`。只讀核對：

```bash
.venv/bin/python results/native_ready_group_2026-12-12/verify.py
```

它以已存path重播全部36source gates／16data lifetime／冷供應／XZ／租用、111個當前候選及54個達標的前推prefix，檢查66次future trials的合法性與原R1 winner、候選沒有刪除、預算、前後state／RNG hash；不呼叫新的path search。完整U(q0,q1,q2)⊗I13亦再核對，三run事件DAG全actor start精確對上120／122／124。Source／plan／profile／code hashes、raw與測試結果見[protocol](protocol.json)／[checks](checks.json)／[snapshot](SNAPSHOT.json)。新generic contracts檢驗冷供應、state／RNG隔離、截斷fallback、並行end-time與原remaining順序；不拿fixtures代替本完整來源實驗。

**462項完整測試一次通過（414.34s），含7項新增generic contracts。5個完整native routes、54個計分prefix、0新mapping、0 physical compiles、0 MC／decode、0 new shots。** TA原目標3／3、QASMBench TA2／7、physical3／10及拒絕分母不變；held-out與次要DEM線不開封，不改同學分支／showcase／舊簡報。

**採納事前資源前推、state隔離與可查成本能力；停止此ready群selector及舊下界selector。** 不增加seed、horizon、權重或L-turn來救這個來源；本例group完成預測已對，繼續加前推深度也不能補上錯置的品質目標。後續回到完整physical gate／protocol支持、必要原法同CPU／完整公開來源門檻，而非再堆局部代理目標。這個pilot沒有證明所有time-aware scheduling無效。

原文版本：[DASCOT2311.18042v3](https://arxiv.org/html/2311.18042v3)（2025-04-28；固定wisq原碼）、[O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)（2026-04-16；III-C Algorithm2）、[Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)（2026-04-06；§3.5.4）、[Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3)（2019-02-03；tile／近似code-cycle規則）。本輪重讀這些固定版本，承認lookahead、方向與時間感知均有先例；本scorer不是O3LS／Hamada的完整artifact重現或新穎性證明，其餘方法／未確認項保留於[文獻門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)。
