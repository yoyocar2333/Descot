# 原生DASCOT observer：可直接審查的15行修改

2026-11-30（Asia/Taipei）。依[報告後方向](POST_REPORT_DIRECTION_2026-11-30_ZH.md)，本輪完成第一個實作門檻：**直接修改隔離的作者原碼，讓原生排程產生可追溯的逐slot紀錄，並證明記錄功能不改既有決策。** 沒有修改簡報、換搜尋方法、加入L-turn懲罰或重新調參。

## 實測結果

以原先凍結的14個來源／layout設定、84組case／seed（60公開、24已看過合成）執行三個模式，共**252次完整原生routing executions**。

| 模式 | 基底 | 完整排程hash對上既有Author參考 |
|---|---|---|
| `untouched` | 未修改的pinned作者原碼 | 84/84 |
| `patched_off` | 原碼加patch，省略trace參數 | 84/84 |
| `patched_on` | 同patch，啟用trace list | 84/84 |

三模式的原生orders tried、實際order evaluations、gate-route calls、score calls及最終Python／NumPy RNG state亦逐組相同。全部2,724個**被觀測slot**通過ready／remaining轉移、gate identity、端口／路徑、資源衝突與完整source trace核對；三模式總共執行3×2,724個driver iterations，不能把單一trace數誤報為全部iterations。

84組保留7,372筆source-operation occurrences，包含同來源在layout／seed間的重複，不是7,372個獨立gates或84個獨立workloads。全部為新假說的development。這是原生整合與等價性證據，既有路由改善結果及Author+Two弱訊號判定維持原範圍。

## 作者沿用部分與本輪diff

基底：[qqq-wisc/wisq@97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。原始`sarouting.py` SHA-256為`0217c7b3c19b4f7f36e4832bf2291797fe21c7d905d7085d3ad4de9528d1a762`。

| 元件 | 本輪處理 |
|---|---|
| 作者`route_gate`／`try_order` | 原碼與AST不變，沿用端口限制與Dijkstra paths |
| 作者`best_realizable_set_found` | 原碼與AST不變，保留原enumeration／SA、接受規則與原始無cap設定 |
| 原criticality reward | 原數值不變；driver外僅包計時，不另評分候選 |
| 作者`sim_anneal_route` | **只增加15行**：尾端optional `trace=None`、記錄前狀態、append完成slot的值拷貝；原return三項不變 |
| Mapping／architecture | 重用原凍結輸入，無新mapping、空間限制或候選裁切 |
| RNG／工作量counters | 沿用舊Author控制的`routing_hooks(original)`與per-state seeding；三模式相同，不冒充未固定亂數的原CLI整體重現 |
| 完整source／ledger | 本組driver外驗證與記錄；不插入作者決策、不改路徑 |

實際[patch](../patches/wisq-native-trace-v1.patch)只作用於`src/wisq/sarouting.py`，保存在獨立git worktree；共用的原作者checkout維持乾淨。移除新增optional參數及兩個observer條件區塊後，**整份module AST等於原始碼**。記錄路徑／qubits為tuple值拷貝，不將native mutable paths交給觀測者；沒有新增RNG呼叫或reward／path試排。

三個模式仍有相同既有研究用seed／counter hooks，這點在protocol明列。它們可用於等價性驗證；本輪單次wall timings不取代前輪獨立重複效能量測。

## 可以追到什麼

每一slot都有ordered remaining IDs、ready IDs、selected IDs／完整paths、剩餘IDs、原生order count；外部ledger再接原source ID、criticality、control／target接點向量、ancilla佔用及mapped data完整存活期。L-turn同時保留ancilla內部bend與CNOT含data接點的完整bend定義，沒有納入reward。

例如完整`3_17_13_compact`、seed1，原生結果仍為26個SCMR slots，36個source operations、31個routed operations全部保留：

| 原生slot（0-based） | ready routed IDs | 選中routed ID → source ID | 原criticality總和 | ancilla faces |
|---|---|---|---|---|
| 0 | 0 | CX 0→1 | 21 | 3 |
| 1 | 1,4 | CX 1→2 | 20 | 3 |
| 2 | 4,2,3 | T 2→4、T 3→5 | 38 | 6 |

source0的X與其餘local gates仍在完整source trace；其零duration是**原SCMR模型**的假設，不能轉述成容錯實作零延遲。T／TDG來源與magic端口沒有刪除或換成S；T路徑若只能識別多個相容magic facilities，就保留候選集合，不虛構唯一factory選擇。

## 時間與資源契約

這輪profile固定為`original_scmr_unit_slot_v1`。只有SCMR start/end為整數；FT makespan τ、H layers、template blocks-z、QEC rounds、Stim TICK、rotation／movement events及physical protected idle皆為**null**，不以0冒充已驗證不存在。

所有原mapping上的data faces自0存活到完整schedule結束，ancilla paths各佔一slot，原magic facilities靜態保留；另記每個mapped qubit未被routed gate使用的slot。這是原SCMR佔用帳，**不是完整surface-code intermediate footprint／protected memory或factory-production模型**。完整source中未映射的宣告register、實體syndrome、H／S／T協議與classical processing等，仍須由下一個同來源FT lowering契約處理。

Routing wall time包含原counter／seed hooks、scorer計時包裝與observer資料構造；scorer inclusive獨立保存，`search_other = routing_wall − scorer_inclusive`。完整ledger／source驗證另外計時，JSON／ZIP寫入在routing計時外。沒有新的lowering、校準、physical compile、Monte Carlo或decode；那些階段不混入routing wall time。本輪不能推導同CPU下的效能優劣。

## 原始文獻及方法重疊

| 固定版本／閱讀範圍 | 對本輪的約束 | artifact／尚未完成 |
|---|---|---|
| [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，§2.1、§4.3／Algorithms2–3 | 原來已有方向端口、criticality及每個time step搜尋 | 本輪實際patch上列wisq固定版；不是新排程方法 |
| [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)，§II-B、§III-C／D | patch操作、rotation時間、方向感知與較低時間成本偏好已有先例 | 本輪未執行O3LS artifact，也沒有完成原法共同域效能比較 |
| [Litinski1808.02892v3](https://arxiv.org/pdf/1808.02892v3)，rules／p.3時間轉換 | tile時間單位約d code cycles，非精確普遍轉換 | 不能由這些規則直接給原CNOT slot或每個bend固定τ |
| [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)，§2.2–2.4 | code beat及lookahead已有；忽略其他操作時間是明示假設 | 原path／projection artifact的既有受限驗證保留；本輪沒有宣稱完整原方法重現 |

SPARO、Synchronization、Demand-Driven Routing Space、CircLS／Patchwork及observable／decoder-aware的其餘精確差異仍見[既有文獻門檻](RELATED_WORK_2026-11-16_GATE_ZH.md)。新增trace不是新穎性證明。

## 測試、快照與下一步

先執行5個新observer／corruption-rejection tests通過。相關routing回歸集26項通過；最初兩項因未還原既有180份公開record而失敗，原log保留為`pre_restore_test_log.txt`，依原ZIP SHA還原後全部通過，未修改舊資料或測試預期。還原全部既有封存資料後，**完整套件282項通過，328.81秒**，見結果目錄`full_test_log.txt`及`verification.json`。

[結果目錄](../results/native_trace_2026-11-30/README_ZH.md)有取樣前提以外的本輪protocol／程式／依賴凍結、504條start／complete journal、index及原始ZIP SHA。研究批次**0 physical compilations、0 new shots、counts／CI及ideal／noisy／DEM hashes=null，μ=0**。既有suite中的physical／p=0驗證另屬軟體回歸，不當成新的研究取樣或編譯比較。

下一步是在這個原生trace上，為**同一完整公開來源**接上有協議／backend依據的方向狀態、中間footprint、完整存活期與FT事件時間軸；先驗證原始unit-time profile與實體時間profile的區別，再考慮改reward。保留所有更好並行候選與無cap基準，L-turn仍只作診斷，不自動啟用μ或開新noisy pilot。
