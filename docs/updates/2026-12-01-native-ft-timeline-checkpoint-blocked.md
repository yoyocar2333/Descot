# 12/01完整公開來源FT時間軸：已執行的觀察與環境中斷交接

2026-12-01，Asia/Taipei。依[11/30報告後方向](../POST_REPORT_DIRECTION_2026-11-30_ZH.md)，本輪接續[原生observer等價性門檻](../NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md)，實作同一完整公開來源的原生排程順序與受限TQEC時間軸銜接。

**提交狀態：本文件是環境中斷後的交接紀錄。新程式、測試、圖、原始ZIP及完整結果metadata已在本輪工作區產生並驗證，但提交前執行環境斷線，尚未讀回／上傳；不能把本文當成已公開的可重現快照，不能將FT時間模型門檻標記為完全通過。** 本文件透過GitHub直接新增，保留既有檔案及凍結結果。下列數字來自中斷前已觀察到的終端結果；缺少公開raw證據的限制亦保留。

## 本輪要解決什麼

以原生wisq driver／enumeration-SA／criticality／path primitives取得完整來源的CX群組，再在固定backend上保留完整H、X、CX、量測及相依關係，記錄實際編譯的方向、事件、完整data存活期、中間sites與ancilla存活。未改reward，未加入L-turn時間或任意硬體cap。

基線研究commit：`50589f04add1bbdc6d698d5dfedc5da64aa5a447`。中斷後重新讀取遠端研究分支，HEAD仍為此commit；本文件的提交另由GitHub記錄，不代表已提交本輪程式。

| 固定項目 | 值 |
|---|---|
| 原生wisq revision | `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca` |
| TQEC revision | `50fa2210597632a79bd266b56a5fb8d9b00747bb` |
| Python／依賴 | Python3.12.14、原`requirements-lock.txt`，安裝後逐項核對 |
| 公開來源 | `pnnl/QASMBench`，`hs4_n4` |
| source revision | `357b942396d5c2b7cbc1c229c585a6ef5ccaebac` |
| source path | `benchmarks/public_2026-11-02/qasmbench/hs4_n4.qasm` |
| source SHA256 | `f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63` |
| 完整來源操作 | 32：20 H、4 X、4 CX、4 terminal measurements；4原始classical outputs均保留 |
| cohort | 已看過來源，僅development；無新held-out家族 |
| 原生layout | 11×11；固定data座標(0,0)、(3,3)、(6,6)、(9,9) |
| seed | 1；沿用既有state-seeded hooks |
| physical profile | 固定d3／k1；H與CX stage各3 template block-z |

普通來源gate、SCMR slot、backend操作與coded physical circuit各自保留；此來源不含T／feedback，其缺席不能用來聲稱已支援它們。完整benchmark及含T支援／拒絕分母仍待完成。

## 中斷前實際觀察

原生兩個slot保留CX群組：第一組source IDs8、9，第二組source IDs21、20。沒有新增搜尋候選或刪除更好的並行候選。Backend同層內排序僅用於確定性lowering。

| 量 | 本輪觀察 | 單位／限制 |
|---|---:|---|
| SCMR routing slots | 2 | 原生unit-time排程 |
| H layers | 7 | 20個logical H分層 |
| CX layers | 2 | 每層2個CX |
| template blocks-z | 27 | 本次固定backend profile |
| Stim TICK | 636 | `stim.Circuit.num_ticks` |
| emitted moments | 637 | TICK分隔的完整電路moments |
| physical sites | 620 | 實際編譯使用座標 |
| data patches | 4 | 全部保留至完整共同讀出 |
| data lifetime | 2548 | patch·Stim-moments |
| logical protected idle | 560 | patch·Stim-moments；不是QEC rounds |
| actual graph cubes／pipes | 136／136 | 實際backend graph |
| compiler z slices | 28 | 不等於27個template blocks-z |
| ancillary cube-slice lifetime intervals | 20 | backend中間結構，非factory生產模型 |
| logical-H wall exchanges | 20 | 從實際ZXCube牆型讀回 |
| τ、QEC rounds、固定ns換算 | null | 未驗證，禁止直接換算 |
| identity patch rotation／data movement成本 | null | 尚無完整實作支持 |

**具體時間模型發現：**同為3 block-z的stage，本次H輸出70 moments、CX輸出63 moments，末端共同讀出21 moments。故7×70+2×63+21=637。這是該固定編譯輸出的測量，不是普遍gate時間或已校準reward。全部28個z slice中，21個slice寬21 moments、7個含temporal-H的slice寬28 moments。

| stage | source IDs | moments區間，左閉右開 |
|---|---|---|
| H | 0,1,2,3 | [0,70) |
| H | 6,7 | [70,140) |
| CX | 8,9 | [140,203) |
| H | 10,11,14,16 | [203,273) |
| H | 15,17 | [273,343) |
| H | 18,19 | [343,413) |
| CX | 20,21 | [413,476) |
| H | 22,23,24,26 | [476,546) |
| H | 25,27 | [546,616) |
| 共同terminal readout | 28,29,30,31 | [616,637) |

X以精確Pauli frame處理，未從source ledger刪除，原量測輸出符號一併驗證。Logical H實現非平凡邏輯unitary；**不能把這20次H牆型交換改稱identity patch rotation**。路徑bend亦不能當作data-patch rotation。

### 原生path與backend的受限銜接

Adapter保留原生CX群組，但使用backend已支持的canonical、orientation-correct路徑；逐層檢查原生path與canonical footprint的聯集位於同board、避開其餘live data、同時操作的完整envelopes互不衝突。若不成立就拒絕，不偷偷序列化。

因此這是**native-order／受限canonical-path銜接**，尚非任意原生幾何path的逐事件FT lowering。這個差異正是下一步native orientation／position state與path整合的工作，不能拿本輪結果宣稱已解決。

| native slot | control／target orientation | 原生control vector／target-neighbor vector | backend control／target vectors |
|---|---|---|---|
| 0 | 1／0 | (0,+1)／(-1,0) | (+1,0)／(-1,0) |
| 1 | 0／1 | (0,+1)／(-1,0) | (0,+1)／(0,-1) |

原DASCOT既有端口方向約束，以上差異不構成首創。未以L-turn推估時間，μ=0。

### 編譯觀測與完整輸出驗證

Read-only observer包裝固定TQEC的`LayerNode._generate_circuits_with_potential_polygons_stream`，只觀察top-level z children、拷貝Stim chunks，並在finally恢復原方法。全域QUBIT_COORDS加逐z chunks及層間TICK重組後，與完整physical circuit逐項相等。

Canonical ideal circuit精確對上原11/02完整hs4 parallel-spacing3資格驗證電路，因此連結其完整Z rank4、4個conjugate-X generator及distance3驗證；不是新增這些舊實驗或重用noisy counts當新結果。本輪另以signed stabilizer flow核對16種signed輸入的4個原始輸出、detector flows及4個末端physical faults，研究pipeline沒有呼叫sampler。

舊資格驗證來源：`archives/public_hs4_2026-11-02.zip`，certificate member為`results/public_hs4_2026-11-02/certificates/hs4_parallel_spacing3.json`。這是精確同電路資格重用，未測量任何新的decoded any-error。

## 呼叫、修正與計時分帳

第一次preflight完成native routing、physical compile及timeline重組後，在fault checker失敗。原因是舊helper注入`X_ERROR(1)`，而Stim `has_flow`忽略noise channels。修正為驗證前將機率1的X/Y/Z_ERROR實體化為確定性Pauli gate，拒絕非unit-probability noise。針對此API行為新增回歸測試。

第一次的程式bytes、protocol、freeze、raw輸出、failure及runlog已在工作區單獨封存。只改fault驗證helper及其測試，未改source／seed／mapping／profile／schedule／ideal／timeline；第二次在fresh目錄與worktree重跑。兩次plan、ideal、timeline bytes相同；native records除timing外相同。第一次拋錯後遺失的perf值沒有補造。

| 研究pipeline呼叫 | 成功main | 保留的preflight | 合計 |
|---|---:|---:|---:|
| native routes | 1 | 1 | 2 |
| physical compilations | 1 | 1 | 2 |
| new noisy compilations | 0 | 0 | 0 |
| new shots／sampler calls | 0 | 0 | 0 |

**0 new shots，μ=0；新counts、CI、noisy／DEM hashes=null。** 完整suite中的舊physical或p=0軟體回歸另計，不能當作新的研究樣本、route batch或效能比較。

成功main的獨立wall measurements如下；都是單次qualification，不是speedup或同CPU優勢證據。

| 階段 | 秒 |
|---|---:|
| routing wall | 0.0010026329998709116 |
| scorer inclusive（routing內含） | 0.000003805999995165621 |
| search other（routing減scorer） | 0.000998826999875746 |
| lowering | 0.03336747399998785 |
| physical compilation | 19.676178843999878 |
| timeline validation | 0.06464798599995447 |
| stabilizer-flow validation | 44.09966039200003 |
| calibration／Monte Carlo／decode | 0 |

繼承的native-only record中`physical_compile_seconds=0`只描述routing函式自身；main backend compile在`physical_compilation_seconds`欄另列，不能誤報整次run未編譯。

## 可從對話保留的hash與測試觀察

| 對象 | SHA256 |
|---|---|
| native full schedule | `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` |
| plan file | `868dafcac7abe57e76c19dc2b36495fc727b3c86e4276389141afefda546b7cf` |
| time profile file | `bef076ac0f43d6e2dccc4ba2e982caba31b079e8df4e9fdb10d0dc30249cdfbc` |
| canonical ideal，SHA256(str(stim.Circuit).encode()) | `d7eaa95e6785c8a622ea10f1569a0ceb562ae09bf7e84ffef3ac0a2311f7cef7` |
| ideal .stim檔bytes，含尾端newline | `d8a1a51e11b419cf1843ca9bd05987794d2a849fc6a1b67bb17d30fe00a3bdf1` |

中斷前終端回報：新增相關測試7 passed（0.91秒），完整suite **289 passed（299.83秒）**；raw replay通過，重建ledger／graph／walls／slices／flows，不新增routing、physical compile或shots。`git diff --check`及本輪程式／profile／來源／snapshot hashes、Markdown本地連結亦通過。**這些log目前仍在失聯工作區，尚未隨本文公開，不能當作已完成可獨立審查的證據包。**

## 確切阻擋及待恢復檔案

工作區：`/workspace/scratch/d6aede0507f0/Descot`。
隔離原碼worktrees位於同scratch的`external/`，原作者checkout保持乾淨。

提交指令在process建立前失敗：

```text
Rejected("Failed to create unified exec process:
exec-server transport disconnected; failed to resume exec-server session:
recovery timed out after 45s")
```

後續最小`pwd`重試回覆：

```text
No usable execution environment is available.
Wait for an environment to become available before using this tool.
```

因此本輪local staging／git commit沒有完成，raw ZIP及圖尚未上傳；此處不補造ZIP SHA。下列是**工作區內的待恢復清單，不是本commit已包含的連結**：

- `native_ft_timeline.py`、`run_native_ft_timeline.py`、`verify_native_ft_timeline.py`、`plot_native_ft_timeline.py`。
- `profiles/native_hxcx_timeline_v1.json`、`tests/test_native_ft_timeline.py`。
- `results/native_ft_timeline_2026-12-01/`：protocol、freeze、journal、summary、accounting、timing、endpoint evidence、artifact hashes、verification、snapshot、所有test／replay logs及raw artifacts。
- `archives/native_ft_timeline_2026-12-01.zip`（工作區曾記89118 bytes）與`archives/native_ft_timeline_preflight_2026-12-01.zip`（143290 bytes）；`archives/manifest.json`的兩個新entry尚未公開。
- `docs/NATIVE_FT_TIMELINE_2026-12-01_ZH.md`、`docs/updates/2026-12-01-native-ft-timeline.md`、`docs/figures/native_hs4_timeline_2026-12-01.png`。
- `.gitignore`、`setup.sh`（安裝後先restore既有raw再pytest）、AGENTS／README及兩份方向計畫的本輪修改尚未提交。**遠端AGENTS不應先寫成FT gate已完成。**

## 可執行下一步

1. 執行環境恢復後，先確認上述workspace與原始檔案是否仍在，重新讀遠端HEAD及`git status --short`，保留所有組員新commit；不要假設本輪未提交的code已存在遠端。
2. 若檔案在，先依`results/native_ft_timeline_2026-12-01/snapshot.json`和archive manifest核對bytes，再執行以下已有工作區指令；verify不重新routing或physical compile：
   ```bash
   cd /workspace/scratch/d6aede0507f0/Descot
   .venv/bin/python verify_native_ft_timeline.py
   git diff --check
   git status --short
   ```
3. 審查實際source diff、兩次執行分帳與freeze，提交完整程式、圖、raw archives、metadata及繁中說明，再讀回遠端commit／tree核對。本交接文件保留為環境失敗紀錄，必要時另補恢復結果。
4. 若workspace已遺失，先記錄不可恢復的raw與未公開hash，從實際遠端重新建立環境與本輪實作；新執行另列為新run，不冒充遺失原run、不重造raw records／elapsed seconds。本輪已知2次routing／2次compile帳不能消失。
5. 完整證據提交後，下一技術門檻是將native orientation／position state與完整footprint path真正綁定，再由backend事件圖驗證makespan；之後才凍結一個native time-aware改動與公平預算比較。保留無cap、全部原合法並行候選及原方法對照。不重做84組observer等價批次，不用新seed救Author+Two弱訊號。

## 原始來源與方法重疊

本輪核對固定版本：[DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3)、[O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)、[Litinski1808.02892v3](https://arxiv.org/pdf/1808.02892v3)、[Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)。O3LS已討論patch操作與orientation/time-aware scheduling；Hamada已有lookahead；Litinski時間單位與code-cycle關係不能直接套成此backend一個TICK或每bend固定時間。DASCOT PDF本輪直接取得失敗；沿用已讀固定版本章節與本輪實際原碼，不聲稱重新讀取成功。其餘原方法共同域／artifact門檻保留於[既有文獻紀錄](../RELATED_WORK_2026-11-16_GATE_ZH.md)。

實際wall／compiler行為依據：[固定TQEC graph compiler](https://github.com/tqec/tqec/blob/50fa2210597632a79bd266b56a5fb8d9b00747bb/src/tqec/compile/graph.py)、[固定TQEC layer node](https://github.com/tqec/tqec/blob/50fa2210597632a79bd266b56a5fb8d9b00747bb/src/tqec/compile/tree/node.py)。TQEC的graph、gadgets與physical compilation屬原作者；本輪adapter、observer、ledger與驗證屬本組整合。未宣稱新穎排程法、完整generic rotation／movement支援、FT makespan改善或decoded-circuit any-error改善。

已交簡報與全部舊凍結結果不變；secondary physical／DEM／readout線維持封存。
