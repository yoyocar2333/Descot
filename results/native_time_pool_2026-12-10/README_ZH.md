# 完整16-wire原作者來源：原生候選池的時間選擇與停止結果

**採納完整來源／資源支援與原生候選池重播；這個下界 selector 未改善時間，停止在此來源調參。** 全部程式、raw與說明集中在本目錄。這是助教指定的抽象 tile 模型，尚不是含T來源的完整編碼容錯實作。

| 同一來源、mapping、11×11資源、seed1 | time step | compile time（wall seconds） |
|---|---:|---:|
| 原生criticality選擇＋TA事件模型 | **120** | **0.025245256** |
| 同一次原生搜尋實際候選池＋time-bound選擇 | **122** | **0.029818127** |

新選擇多2步（+1.67%），單一development paired pilot的勝／平／負為0／0／1。兩時間皆單次暖載入實測，不是統計速度比較、獨占CPU或相同消耗CPU的證據。原生無cap／較佳120步控制完整保留；未以新seed、權重、layout或刪候選救結果。

## 相對原始DASCOT改在哪裡

原始wisq固定在[97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。沿用既有[trace patch](../../patches/wisq-native-trace-v1.patch)與[TA patch](../../patches/wisq-native-ta-cost-v1.patch)，套入新的隔離working copy；本輪不更動這兩份patch或`ta_cost/`凍結compiler。

| 部分 | 沿用／本輪改動 |
|---|---|
| Layout與mapping | 原`architecture.square_sparse_layout(16,'all_sides')`及`phased_graph.build_phased_map`；補齊全部16個宣告wire，而非舊紀錄的3個active wires |
| Driver、列舉／SA | 原`sim_anneal_route → best_realizable_set_found`，原criticality繼續驅動搜尋與SA，不加rollout或新order generator |
| Paths與合法性 | 原`try_order → route_gate`／Dijkstra，TA clock提供當前XZ／占位可行性；不另加L-turn時間或並行cap |
| 可選選擇點 | [run.py::native_pool](run.py)包住原函式，記錄**全部實際試過的orders／paths**；原搜尋結束後才可改回傳winner。原生控制亦計算同樣的shadow score |
| 新score | [run.py::projected_bound](run.py)的完整source-DAG條件下界；只在本批opt-in，未改預設scheduler或μ |
| 驗證 | [verify.py](verify.py)不搜尋／編譯，重播全部候選、選擇、完整事件／租用／data lifetime與logical unitary |

完整source為作者隨附`3_17_13.qasm`，bytes固定於[來源](../../benchmarks/original_route_2026-11-30/3_17_13.qasm)及[provenance](../../benchmarks/original_route_2026-11-30/PROVENANCE.json)：17CX、8T、6T†、4H、1X，共36操作。QASM宣告16 qubits與16個未用classical bits，原本無量測，故本輪也不增造輸出。q3..q15雖無gate，仍全部配置、存活並占位。11×11板上有16個data sites、20個保留cold factory sites；不把factory sites借成額外routing空間。

舊3-active控制重現21 SCMR slots與hash `86c278a7985fe13862909a9d1e1374668895364c5220bfbe98f904c6433630b0`。新full16原碼與patch關閉控制亦各21 slots，完整paths／orders／counts／最終Python及NumPy RNG一致，hash皆`8d023e577722004ad086155730eb437a2e3e48863fd474f2527296a1b899a91e`。**不同板／mapping的舊新控制只作回歸，不作效能收益比較。** TA比較只用新full16同資源控制。

## 凍結設計與確實存在的同池取捨

[protocol.json](protocol.json)與[freeze.json](freeze.json)在mapping／routing前保存；一個mapping（Python／NumPy seed1001）、兩TA模式各seed1、各一次、共同300s原生上限／10000模型步停止條件。Mapping完成後[input.json](input.json)再由[mapping_freeze.json](mapping_freeze.json)固定，之後兩模式使用相同輸入。無新候選路由呼叫，保留原搜尋試到的所有非空候選，沒有只留co-max-R1或移除較好並行者。

條件下界保留已開始事件的真實完成時間；當下選中的CX用2、T／T†用完整運送＋注入時間`len(path)`。未選中的ready路由至少等下一個Commit；未來T至少Move1＋T1，其他依TA表。未來factory等待、rotation與資源競爭放鬆，因此是**樂觀下界，不是完成時間預測**。先最小化下界，再依較大R1／gate數／原winner／原試序破同分。未宣稱下界方法新穎。

兩模式各51個實際native order trials；各8個front有多個互異候選。原生模式有3個front的下界不同，證明非所有候選相同。第一個分歧前綴與完整pool完全一致，見[analysis.json](analysis.json)：

| time=12、front index2、同一pool | 原生winner | time-bound winner |
|---|---:|---:|
| routed gate ID／來源gate | 2：T(q1) | 4：T(q0) |
| 原criticality R1 | 19 | 18 |
| 樂觀完整DAG完成下界 | 59 | 51 |
| factory至data端口的native path | 79,80,69,58,47,36,25,14,13,2,3 | 25,14,13,2,3 |

pool SHA256：`470dc5e15c6c6b8ee7c1e52ba1a0f685d369d4752f1c21a9b3b8979d60964813`。之後選擇會改變state與後續pool，因此僅稱**每個決策的同候選池score消融**，不能宣稱兩完整run使用相同全域pool或相同CPU消耗。第一個分歧的較小下界沒有導出較小最終makespan；這個反例足以停止本候選，不代表所有time-aware方法皆無效。

## 幾何、等待與完整來源驗證

| 量 | 原生 | time-bound |
|---|---:|---:|
| 16個data的完整patch·steps | 1920 | 1952 |
| protected idle patch·steps | 1766 | 1810 |
| magic-state逐鄰格Move事件 | 72 | 60 |
| 動態租用tile·steps | 1142 | 998 |
| 全配置＋中間footprint聯集tile·steps | 5154 | 5094 |
| 完整CX contact-path bends／faces總和 | 55／105 | 55／105 |
| 完整magic contact-path bends | 36 | 30 |
| prepare magic／T／T†／CX | 14／8／6／17 | 14／8／6／17 |

聯集每一步含全部16 data、20個保留factory位置與所有中間租用，不重複計數；動態租用量另外列出。較少Move／占用與較長等待同時存在，不能把幾何收益當完整時間收益。路徑bend是診斷，不等於data rotation，這兩案沒有identity Rotate。

clock驗證全部36 source IDs／依賴、原XZ與位置state、全部Move中間footprint／data與magic lifetime、Commit共用時鐘與硬資源。Logical驗證比較完整active 8×8 unitary，最大誤差`1.7763568394002505e-15`（允許global phase）；13個spectators無gate，所以完整16-wire作用因子化為`U(q0,q1,q2) ⊗ I(q3..q15)`。這是完整理想source語義驗證，spectators沒有從配置／執行帳刪去。

本批TA完成作者原目標來源集合3／3；原QASMBench TA集合仍2／7、physical集合仍3／10，各分母與未支援項分開見[coverage.json](coverage.json)。不提升含T physical支援：本模型理想magic／frame處理不等於物理注入、條件式S或fault資格。同學兩份穩定子幾何的[既有審查](../../reviews/peer_t_2026-12-09/README_ZH.md)原判定不變。

## 時間欄位與可重現帳

| 欄位 | 原生 | time-bound | 單位／範圍 |
|---|---:|---:|---|
| 原unit-time SCMR slots | 21 | 21 | 獨立原碼／patch-off控制；不是TA clock |
| TA native launch fronts | 27 | 27 | 有gate啟動的front，不含只等待的Commit |
| TA makespan | 120 | 122 | 助教表的time step |
| LS τ／H layers／template block-z／QEC rounds／Stim TICK／ns | null | null | 未做轉換或physical compile |
| Mapping | 0.000426896 | 共用 | seconds，獨立於compile |
| Frontend | 0.003394953 | 0.004045868 | seconds |
| Native driver inclusive | 0.021351371 | 0.025099191 | 包含下列model／scorer子項，不能相加重算 |
| TA model／lowering | 0.012889481 | 0.015225819 | driver內實測seconds |
| Bound scorer | 0.000568835 | 0.000520030 | driver內實測seconds |
| 原R1 scorer | 0.000014462 | 0.000015274 | driver內實測seconds |
| Pool記帳其餘 | 0.000359792 | 0.000387150 | driver內實測seconds |
| Compile wall總計 | 0.025245256 | 0.029818127 | 暖import frontend＋clock setup＋driver＋ledger；不含mapping／I/O／驗證 |
| Calibration／physical compile／MC／decode | 0／0／0／0 | 0／0／0／0 | 未執行，不是零成本physical操作 |

[summary.json](summary.json)與各模式`timing.json`保留完整精度；[journal.jsonl](journal.jsonl)保留mapping／五次研究routes起迄。主比較時未並行執行測試；wall time沒有獨占CPU保證。共**1 mapping、5 native routes、0 physical compiles、0 new shots、μ=0**。軟體測試自己的p=0／deterministic fixtures分帳，不冒充研究取樣。

Source SHA256：`37b69d5400fe5ee15f651afbbe291eeb418bc982319efe5ace455041ddb4ad87`；各source／plan／profile／logical matrix／程式hash在protocol、每模式summary／verification及[SNAPSHOT.json](SNAPSHOT.json)。Physical ideal／noisy／DEM hashes皆null；不產生noise模型、不宣稱decoded-circuit改善。

Python3.12.16、全部依賴與原wisq revision固定於protocol。只讀重播：

```bash
.venv/bin/python results/native_time_pool_2026-12-10/verify.py
```

這會核對凍結hash與全部原始候選／score／完整事件／資源／unitary，不呼叫mapping、`route_gate`、physical compile或sampler。`run.py prepare/run`是新實驗入口，既有protocol／journal存在即拒絕覆寫；要重做必須另外準備全新輸出與worktree，不能重寫本快照。測試與舊快照完整性詳見[checks.json](checks.json)。導航五頁允許持續維護；本snapshot不凍死它們，歷史版本以原publication commit驗證。

## 原文差異與研究決策

本輪重讀原文固定版本：[DASCOT 2311.18042v3](https://arxiv.org/html/2311.18042v3)（2025-04-28，§2／§4與原碼）、[O3LS 2604.15099v1](https://arxiv.org/html/2604.15099v1)（2026-04-16，§II-B／III-C Algorithm2）、[Hamada 2401.15829v6](https://arxiv.org/html/2401.15829v6)（2026-04-06，§3.5.4）、[Litinski 1808.02892v3](https://arxiv.org/html/1808.02892v3)（2019-02-03，tile-model rules）。方向／移動狀態、最小高度目標與lookahead皆已有先例；這次的pool observer／樂觀DAG選擇是本repo的受限實驗接線，不作新穎性主張。沒有在本輪執行這些其他方法的artifact或完成公平原方法效能對照，不能據查無論文或改名宣稱首創。其餘方法的既有版本／重疊／未確認項繼續保留於[文獻差異門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)。

**停止本來源／此bound selector的seed、mapping、L-turn與權重增生。** 可採納的是完整16-wire來源支援、原碼關閉等價、真實同池取捨與可查的負結果；下一步先釐清實際future factory／資源衝突是否足以解釋排序失準，再決定是否值得另凍結資源感知修訂。沒有有據可驗證的修訂就停止這個候選；新家族、等CPU／原方法控制、完整physical T與未見資料門檻仍未通過。全部已見來源僅development，held-out不開封。
