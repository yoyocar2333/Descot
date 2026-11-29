# 完整公開BV的共同PPM、存活期與資源契約

日期：2026-11-29（Asia/Taipei）。本次依明確的讀出研究續行要求，完成必要原方法比較的一項支援增量；11/30路由簡報、組員版本與既有研究結果均保留。

## 解決哪個阻擋

11/28的原生CircLS控制已能保留完整公開BV及原始兩個輸出，但九個gate-level最短plans均被原frontend吸收到同一個PPM電路。重複編譯九個plans不會形成九份競爭實體電路。

本次改在**同一固定PPM表示**中保留全部兩個合法順序，並以相同placement、birth orientation及完整存活期編譯。這讓原作者scheduler reference與兩份完整實體候選能使用相同語意與資源政策，是後續公平方法比較的介面。PPM換序、Clifford absorption、affine reconstruction與lifetime hook都是已知／原作者方法，本組新增的是完整公開來源的共同契約與可追溯驗證。

## 固定內容與完整語意

| 項目 | 本次契約 |
|---|---|
| 公開來源 | MQT Bench `8f919416457d76b256930443078334021634236f`，完整`bv_n3_11.qasm` |
| 原始來源SHA256 | `837045f834e064c3a0d73c8ac4a85e11e441c84ec3100608c28a2f7279e0c83d` |
| 指令與classical mapping | 全9原指令／13個CZ展開後指令IDs保留於來源trace；原q1→c0、q2→c1，不添加q0為應用輸出 |
| 原作者backend | CircLS `1501f632f28e54188e57042abeaf450c3a300870`，文件化`compile_ppm_sequence`入口 |
| 共同IR | 原作者完整Clifford pullback、原輸出選擇與native passes；零輸入時兩個原輸出為`−Z0Z1`、`−Z0Z2` |
| 完整候選 | `ppm01=[0,1]`與`ppm10=[1,0]`，兩個commuting joints的全部排列，沒有抽掉候選 |
| 固定placement | q0=(1,1)、q1=(3,1)、q2=(1,3)，沿用作者Square Sparse家族、row-major；各patch birth orientation均X_horizontal |
| 完整存活期 | 三個data patches皆從PPM index0存活至1；一起初始化，維持至共同最後PPM，含未量測旗標q0 |
| 並行 | native `parallel_steps=True`；兩個PPM共用q0，原disjoint-patch共享window規則要求分開執行，不加人造cap=1 |
| 原生reference | 原`prepare(..., scheduled=True)`／`schedule_ops`在同IR選出ppm01；亦以同一完整存活期與固定placement編譯 |
| Noise／decoder | CircLS原`inject_uniform_noise(p=.001)`；ordinary uncorrelated PyMatching MWPM，全部兩原輸出的any-error為未來目標 |
| 編譯預算 | 兩候選×8 signed inputs＝事前固定16次native builds；無探索性額外compile；每個offline資源控制皆讀完整2 rows |
| 抽樣 | 0 new research shots，seeds=[]，counts／CI=null；取樣權限=false，μ=0 |

`protocol.json`及含全部code/source/plan/family-split/author hashes的`freeze.json`在第一個compile之前寫出，執行時逐項核對。這是本次資格化協議，不是尚未完成的完整取樣設計凍結。

## 完整輸出與順序的對應

交換PPM順序時，一併交換執行stream中的signs並重建record ordinal，再以`m_load_trace`及原作者reconstruction回到**固定的原始c0、c1順序**。不能只交換ops而沿用舊classical順序，也不能拿p=0常數tracker當帶噪輸出。

每候選八種signed inputs都檢查來源完整X/Z tableau generators、實際物理measurement-record closures及原始符號。每份電路對兩個獨立輸出欄位各注入一次真實反對易Pauli，確認輸出flip mask，而非僅在理想情況比對常數。完整DEMs均可建ordinary MWPM且graphlike distance=3。

## 存活期、等待及資源單位

兩個候選的logical protected-idle帳均涵蓋所有3 patches及全部2個PPM layers：總data lifetime=6 patch·PPM-layers，總protected idle=2 patch·PPM-layers。ppm01的q1在第二層等待、q2在第一層等待；ppm10互換。這是**邏輯PPM層帳**，不能當作全部實體idle moments或QEC rounds。

完整實體電路另保存原作者`circuit_stats`對所有physical qubits（含ancilla／corridor）的holding intervals、moment occupancy、patch live windows，以及全部QUBIT_COORDS、原native routes與rotation log。兩候選皆159 physical sites、10個measurement-containing moments、65個Stim TICK、815 qubit·measurement-moments，三patch的實際live windows皆1..10。後者單位依作者欄位`qubit_rounds`定義，本案明稱measurement-moments；未驗證成QEC rounds。

CX routing step、H layer、template block-z及QEC rounds填null；不將2個PPM layers換算為10個moments或65TICK。物理idle-moment的逐操作歸因仍未接通，保留為下一個方法支援門檻；不能讓邏輯層帳冒充該門檻已完成。

完整共同座標catalogue由兩個已資格化完整電路得到159 sites，所有ideal與noisy remap後的完整DEM逐一精確相同。這是固定比較catalogue，**不是實測硬體cap**；本次沒有加新的空間限制，全部兩個候選及無cap原生reference均保留。

## 原方法與成本比較的界線

同IR的native scheduler reference是ppm01。時間優先、總實體holding優先兩項offline資源基準都讀相同2-row池與2-row budget，全部平手，因此保留原reference；不把不同circuit hash當解碼率不同，也不以tie-break製造改善。

16次編譯的32個native `_route_result` requests逐call計數。`compile_inclusive = route_result_seconds + compile_other_seconds`，另記frontend、graphlike detector pass、exact validation、noise／DEM／matching construction與distance。Route-result hook只覆蓋原生該函式的時間，**不是完整router／online scheduler計時**；scorer、calibration、Monte Carlo及sampling decode未執行則填null。這些逐call秒數是工作量帳，不作同CPU或統計效能優勢主張。

原DASCOT／Hamada的gate-level或3D表示，與此native Pauli表示仍有不同lowering與路由資源定義。O3LS／SPARO原可執行控制也尚未核實。因此本次只完成共同PPM/lifetime/placement的一項實體支援，不標記整個必要原方法或online budget門檻通過。

舊的optimized／first-use CircLS電路與本次full-lifetime／row-major電路分開保存，不用先前73TICK與本次65TICK的跨政策差異宣稱排程收益。11/28的32主批、32preflight與1探索性compile原帳全保留；本次另為16次。

## 文獻與方法差異

精確版本、實際讀取範圍與失敗狀態見`results/common_ppm_bv_2026-11-29/literature_versions.json`。Hamada的look-ahead BFS／3D Dijkstra、O3LS的Pauli轉換與rotation/movement、SPARO的PPM ordering／idle recurrence、Synchronization的slack政策，以及CircLS／Patchwork／AlphaSyndrome／PACE的lifetime／observable／decoder-aware先例繼續保留。

本次取得Hamada v6、O3LS v1、SPARO v2、Synchronization v1與AlphaSyndrome v2的原始頁面／submission history；CircLS v2、Demand-Driven v1與Patchwork v1的HTML/PDF存取受DisabledError阻擋，沿用先前已讀固定版，不聲稱本次讀完或確認最新版。CircLS完整固定程式與API文件已直接取得、閱讀及執行。搜尋仍未核實原O3LS／SPARO可執行artifact，不推論不存在或首創。

## 研究決策與下一步

本次讓共同完整PPM支援域得到兩份不同的、全資格化的公開應用電路。現在可以精確定位表示、存活期、geometry與編譯工作的比較範圍；還沒有證明讀出成本的新增排序訊號。

接著先補物理idle時間歸因、必要原方法／resource contract與online候選預算。raw equal-Pauli v1維持停止，不用此雙候選池立即調參／校準。待機制支持一次修訂並通過共同方法門檻後，再凍結完整basis、noise／decoder、seeds、shots及停止規則，進行development pilot。Held-out家族與labels繼續封存，μ=0。

```bash
# 已鎖定Python3.12主環境，並依既有程序建立CircLS overlay
/path/to/circls-env/bin/python run_common_ppm_bv.py --prepare --output /tmp/bv_ppm_fresh
/path/to/circls-env/bin/python run_common_ppm_bv.py --execute --output /tmp/bv_ppm_fresh
# 預設已保存的本次結果：完整artifact replay，0重編／0shots
/path/to/circls-env/bin/python verify_common_ppm_bv.py
.venv/bin/python -m pytest tests/test_common_ppm_contract.py -q
```
