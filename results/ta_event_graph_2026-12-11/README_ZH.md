# 完整事件圖：從原生已存路徑定位供應等待與排序失準

**新增可逐gate核對的TA事件圖與critical-path證書，不必重新搜尋或編譯電路。** 原生完整來源的五份時間軸全部由相依、按需magic供應與原資源次序精確重建；沒有把已知start time寫成錨點來硬湊答案。這補上上一輪「較少Move卻更慢」的機制證據，原time-bound selector仍維持停止。

| 完整已存來源／plan | 精確重建time step | 本輪新增compile time |
|---|---:|---|
| 原作者3_17_13，native | **120** | null，未重編 |
| 同來源，stopped time-bound | **122** | null，未重編 |
| 完整QASMBench qec_en_n5 | **33** | null，未重編 |
| 完整error_correctiond3_n5，Compact | **96** | null，未重編 |
| 同來源，SquareSparse | **96** | null，未重編 |

這五列是既有plan的新增機制分析，**不是五個新benchmark、五次新routing或新的效能比較**。原編譯時間120／122步兩案的0.025245256／0.029818127秒仍見[原凍結結果](../native_time_pool_2026-12-10/README_ZH.md)，未覆寫或重測。所有新raw／code集中此目錄，正常閱讀只需本頁。

## 與原始DASCOT的關係

[run.py::replay](run.py)直接重用pinned wisq `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca` 的純函式`executable_subset`，逐次重建原driver的remaining／executable順序；逐個Commit重播現有`TileClock.local`、`demand_supply`、`launch`。沿用既有原生driver／enumeration-SA／criticality／Dijkstra的已存paths，**不修改原碼patch、搜尋器、TA表、magic-policy或預設selector**。重播時將`route_gate`／`try_order`／`best_realizable_set_found`／`sim_anneal_route`設為禁止呼叫，誤呼叫即失敗。

本輪新加的是`event_graph`、一般start-time DAG的`longest`、供應readiness trace及驗證入口。五份完整source、layout／mapping／初始XZ、data／factory位置、全部量測與classical DAG、source gates、micro-Move、完整corridor／租用與data／factory lifetime逐byte引用舊資料；沒有再複製五份輸入。XZ／位置／中間占位每個已存front皆一致。兩個原作者plan的全部**37＋37個已存互異候選**，也在各自相同state以clone clock檢查完整footprint／依賴／冷magic資源合法性，未新求任何path。

候選以各front的ordered gate/path tuple去重，包含order不同但幾何相同者；74是已存state／candidate的檢查次數，不是74種互異physical circuits或新完整排程。

## 事件圖如何形成

每個source操作一個macro node，另為每次magic準備建node。T／T† node的span包含原有逐格Move鏈＋1-step注入；所有micro-events與相對offset仍由完整clock重播核對，沒有把T本身成本從1任意改成路徑長度。零時長H／Pauli／原量測也保留source IDs；init／release／Commit及共同完整patch lifetime保留在raw clock，Commit不是額外串行加到每個gate。

| Edge種類 | 實際約束與界線 |
|---|---|
| `source_dependency` | 全部原gate／classical predecessors；後gate須等前source macro完成 |
| `magic_supply` | 實際被消耗的單次準備資源須完成；禁止未準備、重複消耗或提前覆寫 |
| `observed_demand_readiness` | 從原程式當下ready-T集合、global準備／可用inventory、實際free factory選擇，取得這個**已發生policy branch**的ready-count條件；不冒充硬體強制依賴 |
| `fixed_lease_order` | 所有中間tile租用的已觀察次序與相對offset；不宣稱這個path／次序在所有合法排程中必須如此 |

計算`start(v) ≥ start(u)+lag`的最長路徑。原start times僅供核對，**不作固定release-time edge**；若有任何未解釋gap、cycle或不合法資源，資格驗證即拒絕。此批五案所有actor的gap均0，而非只對最終數字。Standalone identity Move／Rotate的額外state-release adapter本輪尚未資格化，會明確拒絕；現有TA／physical動作實作與原支援帳保留。

所有node、逐tile edges、拓樸次序、critical path與準備觸發trace在五份case JSON（從[summary.json](summary.json)找case名稱即可）。這是**事後完整plan／已發生policy的certificate**；不是未見候選的預測器、一般硬體下界、新physical circuit，或單一決策的因果介入。

## 新證據：只補未來path長度仍不夠

以同一組完整已存records，逐層加入依賴。以下數字是移除部分edges後的**描述性放鬆值，不是新的合法候選排程**：

| 保留的資訊 | native | time-bound |
|---|---:|---:|
| 完整source DAG＋事後已知每gate真實macro span | 72 | 70 |
| 再加實際magic準備／消耗關聯 | 78 | 76 |
| 再加已觀察按需供應的readiness規則 | **120** | **122** |
| 再加全部已存中間tile租用次序 | **120** | **122** |

因此，即使事後知道全部T路徑長度，僅對source DAG加權仍錯排這一對方案。關鍵不只在總Move數，也在何時觸發準備、哪份資源由哪個T消耗，以及相依匯合。加入lease edges沒有再拉長這兩份已定路徑的critical path，**不代表幾何可忽略**：幾何已影響可選pool、factory分配及macro span。單加一個bend／距離／總等待權重，尚無本例可採納的修訂依據。

這不是說factory必須按此policy才物理合法。準備觸發是既有compiler的cold demand政策；預先大量準備或改policy會是另一個必須公平凍結／比較的問題。本輪沒有放寬它、增設factory或刪去較佳native控制。

## 同pool分歧的可查局部證據

時間12的首分歧pool完全相同，SHA256 `470dc5e15c6c6b8ee7c1e52ba1a0f685d369d4752f1c21a9b3b8979d60964813`。原生先取T(q1)，time-bound先取較短的T(q0)；時間14的後續pool因前一選擇而不同，不能把完整差異全歸因於一個決策。

| 已觀察trajectory | 時間14後續選擇／相依匯合 |
|---|---|
| native前綴 | q1已在12→23；q2於14從factory77出發，macro span9，完成23；第一個CX匯合於23 |
| time-bound前綴 | q0已在12→17；實際後續取q1先用factory77、q2改用factory5且span11，完成25；第一個CX匯合於25 |
| 同time-bound前綴、時間14原生R1 order（已存但未採用） | q2先取factory77會使q1繞更長的已存path；局部匯合要到31；time-bound的後續選擇已把31補回25，但仍晚於native的23 |

這些局部fork均只驗證原搜尋已試過的路徑與相同前綴state，不新做routing。完整五來源驗證另保留；局部fork不是kernel冒充完整應用，也不是新完整run。原始steps、candidate索引、spans與匯合在[mechanism.json](mechanism.json)。

## 可重現、計時與採納決策

[protocol.json](protocol.json)／[freeze.json](freeze.json)明示為**post-hoc development分析**，程式與已知輸入在正式五案batch前固定；不是宣稱這個機制假說在上輪資料曝光前已註冊。準備供應／完整clock重播和graph分析分開計時，兩個author案各約0.060秒／0.0012秒；不是新compile、routing、scorer加速或同CPU方法勝負。其餘精度與範圍見summary。SCMR slots不由本圖重算；LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns轉換皆null。

使用Python3.12.16與原固定依賴。核對方式：

```bash
.venv/bin/python results/ta_event_graph_2026-12-11/run.py verify
```

`prepare`／`run`是新目錄的產生入口；既有freeze／summary存在時拒絕覆寫。`verify`只讀完整case certificates與snapshot，會做5案確定性event replays／74次已存candidate footprint檢查，不呼叫mapping／routing／physical compiler／sampler。新增10項契約檢查涵蓋五份完整source、缺magic、漏供應依賴、零時間／並行、cycle及兩個連續決策的反例；完整suite與舊快照核對記錄見[checks.json](checks.json)。

本輪**0新mapping、0新routing、0新compile、0 Monte Carlo／decode、0 new shots，μ=0**。新snapshot包含完整source／plan／程式／profile hashes；physical ideal／noisy／DEM hashes維持null。既有原目標TA支持3／3、QASMBench TA2／7、physical3／10及所有未支援分母不變；已見來源僅development，held-out保持封存。工作區曾短暫連線中斷，恢復後仍由相同遠端535abc2與乾淨原碼接續，沒有遺失／補造研究raw。

**採納：完整按需供應重播、無錨點事件DAG、critical-path證書及局部合法候選驗證。維持停止：原time-bound selector；不新增seed／權重／layout或L-turn救結果。** 下一個selector修訂至少要能在事前預測供應就緒與下一次相依匯合，並計入其額外搜尋／CPU成本；若沒有有據可測的廉價方案，就停止此候選。完整physical T／校正、必要原法公平比較與新家族held-out門檻仍保留。

## 原文版本與重疊

本輪重新讀取：[DASCOT 2311.18042v3](https://arxiv.org/html/2311.18042v3)（2025-04-28；原生依賴與SCMR抽象）、[O3LS 2604.15099v1](https://arxiv.org/html/2604.15099v1)（2026-04-16；III-C／Algorithm2動態patch與ready DAG）、[Hamada 2401.15829v6](https://arxiv.org/html/2401.15829v6)（2026-04-06；§3.5.4最小高度／lookahead）、[Litinski 1808.02892v3](https://arxiv.org/html/1808.02892v3)（2019-02-03；tile rules與code-cycle近似界線）。依賴DAG、最長路徑、時間／方向感知、lookahead和magic供應均有先例；本輪是repo中的接線與驗證能力，不稱首創或O3LS／Hamada完整重現。DASCOT HTML僅提供部分正文，原碼固定版本是本輪runtime核對依據；其他方法artifact未在本輪執行，其差異與未知項仍見[既有文獻門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)。
