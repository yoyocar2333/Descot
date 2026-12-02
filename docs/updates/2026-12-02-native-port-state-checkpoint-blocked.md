# 12/02原生方向／actual-XY增量：驗證完成、提交前環境中斷

> **後續恢復：**環境恢復後，117份runtime、167份raw與原ZIP SHA完整找回，沒有重跑研究route／compile。Python環境與部分暫存logs需重建；恢復後重新驗證並補上完整source／raw／圖／metadata，見[正式結果](../NATIVE_PORT_STATE_2026-12-02_ZH.md)及[重播入口](../../results/native_port_state_2026-12-02/README_ZH.md)。以下保留中斷當時的狀態，不覆蓋歷史觀察。

2026-12-02，Asia/Taipei。此文件是第二個增量的交接紀錄。**原生方向新程式、5份新ideal電路、167份raw、圖與logs已在本輪工作區完成並驗證，但提交前環境再次斷線；它們尚未上傳。本文不是該增量已完成的可重現快照。**

本文件新增前再次讀取遠端，研究分支HEAD仍為`e2fb772583276e7257d4127c7fd35a8c42543d53`。該commit的[canonical銜接／完整時間軸](../NATIVE_FT_TIMELINE_2026-12-02_ZH.md)與40份raw已公開、可重播，維持有效。本文件透過GitHub直接新增，只保存本輪已觀察到的數字、限制及恢復程序；不能把尚未公開的新程式／raw列成已提交成果。

## 本輪實作及用途

接續已提交的canonical bridge，本輪嘗試將**完整source的方向state直接接入原生DASCOT端點選擇，並將實際選中的全部XY頂點原樣lower到backend**：

- 固定wisq revision `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`、Python3.12.14、原依賴lock及TQEC `50fa2210597632a79bd266b56a5fb8d9b00747bb`。
- 隔離worktree先套既有observer，再套新的optional port-state patch；新diff為15行新增／2行刪除，淨增13行。原driver、enumeration-SA、criticality、Dijkstra及其餘函式AST保持原樣。
- `sim_anneal_route`尾端增加`front_state=None`；啟用時每front由完整source／已完成CX集合算H-first prefix、位置、方向、Pauli frame與ready IDs，交回同位置的mapping及不可變方向tuple。
- `route_gate`保留原Dijkstra與端點候選迴圈，依方向在原vertical／horizontal neighbor函式間選擇。Default模式省略callback與方向tuple，保留原固定ports。
- 實際native path在第一個既有turn加入一次向前temporal edge，沿用既有兩slice／單一odd-kink backend契約。XY頂點不增加、不換canonical、不插入任意rotation、不裁掉同時gate；無合法lift就拒絕。
- 完整公開hs4保留32操作、4原始輸出與全部DAG；logical H造成的方向改變不是identity patch rotation。位置保持固定，movement／identity rotation及未驗證τ／QEC／ns換算仍null。
- 本輪只處理已宣告的完整H/X/CX/terminal-readout domain。T／TDG／feedback的physical lowering仍拒絕；完整含T default回歸不冒充其magic-state／校正支援。

這是原生state／實際幾何接線的工程增量，沒有新reward、lookahead、L-turn權重或新穎性主張；所有資料僅development。

## 中斷前已觀察的實測結果

兩份default完整records（hs4及含T的3_17_13 Compact）除timings外，paths、observer、搜尋／score counters及最終Python+NumPy RNG hash逐欄對上舊凍結參考：

| default來源 | 完整schedule SHA256 |
|---|---|
| hs4 | `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` |
| 3_17_13 Compact | `fc4d74f6718596a1554bd313f7c79efb0140408316f9bfa7706cabcd1a6fb41c` |

這兩次是新patch的必要default controls，沒有重跑84組等價批次。完整含T來源與原參考仍保留在既有公開archive；這不是T physical支援。

原生方向模式的兩個front states為`[1,0,1,0]`與`[0,1,0,1]`。實際完整route records中的selected rows如下；每個數字path是11×11 board上的ancilla vertex ID，兩端data仍由固定mapping給定：

```json
[
  [
    [0, [0,1], [1,12,23,34,35]],
    [1, [2,3], [73,84,95,106,107]]
  ],
  [
    [3, [2,3], [83,84,85,86,97]],
    [2, [0,1], [11,12,13,14,25]]
  ]
]
```

四個CX原生XY頂點皆保留到實際編譯graph；兩個native同時群組保留，沒有serial fallback。第一個turn是事前固定的lowering規則，不是最佳pivot搜尋。既有canonical候選及較好並行候選保持可用，不能將不同lift的資源差說成同pool／同CPU的演算法收益。

| 完整同來源量 | 既有已提交canonical bridge | 本輪本地actual-native-XY觀察 |
|---|---:|---:|
| SCMR slots | 2 | 2 |
| H layers | 7 | 7 |
| template block-z | 27 | 27 |
| Stim TICK／emitted moments | 636／637 | 636／637 |
| actual physical sites | 620 | 618 |
| data lifetime，patch·moments | 2548 | 2548 |
| logical protected idle，patch·moments | 560 | 560 |
| logical-H wall exchanges | 20 | 20 |
| actual cubes／pipes | 136／136 | 136／136 |
| τ／QEC rounds／固定ns | null | null |
| measured fault distance | 既有canonical distance3證據可追溯 | null |

本例makespan持平，單一development幾何對照為勝0／平1／負0；不是scheduler統計。618sites只是不同時空lift的使用量，未證明容錯或排程優勢。未為本例調權重、換seed或刪除更好的候選。

## 完整ideal／phase／probe驗證

本輪先凍結117份runtime檔案hash、source／code／profile／seeds／停止規則及五種qualification boundary basis，再執行：

1. 原始Z輸出的完整ideal physical circuit。
2. 四份conjugate-X generator qualification circuits；它們保留全部source／composition／data memory，只改資格驗證basis，不當成另外四個benchmark家族。

五份皆有4個完整observable relations、3672個detector flows；各一次signed baseline flow check，再用標準F2 Clifford Pauli傳播同時追蹤4個signed-input及4個末端physical fault probes，涵蓋16種輸入符號。原Z電路另核對全部4個原始classical outputs及X frame符號；四個X targets皆在相應實際compiled observable span。全部通過。

Stim signed baseline API文件界為每call2^-256 false accept，Pauli差分是確定性的已知代數；不是新的量子排程貢獻，也不是對噪聲的Monte Carlo。`nominal_distance=3`，但**新geometry的`verified_fault_distance=null`**，不能直接重用不同canonical電路的distance3資格。沒有新增noise／DEM成本、noisy pilot、decoder或compiled sampler。

### 可從本輪工具輸出保留的hash

| 對象 | SHA256 |
|---|---|
| 公開完整hs4 source | `f362ca9ffd7f045f517dfe4d67350794ac998f4eb427586a804eed9379340f63` |
| 新oriented native schedule | `17bc3c93e38d63b0cc20b651562d7e7f3afc308230ce5665f171adcaa14a032f` |
| 新plan file | `4f05002ac2b7c01cd4dae99b5702c3581ec88db123a72cdf46f0b0347dfd314b` |
| original_z ideal | `4012a17b965e4dca9faf132c42b434aea0e84bc5140ca0f172aa1258cb4638b3` |
| conjugate_x0 ideal | `143b77e3d029e081274d8b6f405e0ed14f53685e6d2b163d76fffc9dd6a872e1` |
| conjugate_x1 ideal | `56953e023c73ee3c881fc4fe543664ab0e6805605ee3f877f5caea089f7879de` |
| conjugate_x2 ideal | `1937f0596f97e512c4ea0e26271f3b5ba455bb6740156253b53b1e348c7d24bf` |
| conjugate_x3 ideal | `616ed4150981899bd39ea89984f7ea5879b35ef7c3cd28398cd273ad547e2a7c` |
| 尚未上傳的新raw ZIP | `79b9e81be8193b9afdf5808f51ec1c037f95d833742d0a26b89fb6a04227c826` |

Ideal hash definition為SHA256(str(stim.Circuit).encode())；不是含newline檔案bytes的SHA。新ZIP曾在工作區驗證為415098bytes／167檔案；**本commit不包含該ZIP，不能視為已可下載或可獨立重播的證據包**。117份code hashes、protocol／profile file hashes及每個raw file hash未全部輸出至對話，不補造；恢復後須讀回原始freeze／manifest核對。

## 呼叫與計時分帳

研究批次**3 routes（2default controls＋1oriented）／5 ideal physical compilations（1benchmark＋4phase qualifications）／0 new shots／0 new noisy compilations，μ=0**。不包含稍早已提交canonical bridge的1route／1compile，也不包含software suite內的舊physical／p=0回歸。新counts／CI／noisy／DEM hashes=null。

| Main oriented階段 | 秒 |
|---|---:|
| routing wall | 0.000691652000114118 |
| scorer inclusive（routing內含） | 0.000002412999947409844 |
| full-source front-state callback（routing內含） | 0.00009519300010651932 |
| search other | 0.0005940460000601888 |
| source／path lowering | 0.00025494000010439777 |
| original_z graph lowering | 0.028976037000120414 |
| original_z physical compile | 18.640023792999727 |
| original_z ideal qualification | 40.351536743 |

四份X qualification physical compile分別為17.37011130100018、17.195705241999804、16.928756094000164、17.170717145999788秒；其qualification為41.86578582199991、42.29336873700004、41.600618020000184、42.1858105729998秒。Routing／5份physical compilation串行、在完整回歸開始前完成；qualification與回歸部分重疊。這是呼叫帳，不是速度或同CPU方法比較。時間軸驗證／artifact I/O未獨立量測，不能填0。

終端已觀察：**完整suite297 passed（289.98秒），封存後artifact test另1 passed（0.96秒），合計298項覆蓋。** 獨立replay五份完整source／graph／時間軸／slices／basis／probes通過，0新routing／physical compilation／shots。Logs目前無法讀回，尚未公開；本文只保存已觀察的回報，不替代raw證據。

## 具體環境阻擋

本輪原工作區為`/workspace/scratch/d6aede0507f0/Descot`。新的isolated worktree為同scratch下`external/wisq-native-ports-2026-12-02`。原作者checkout維持乾淨。

在提交前寫入最後一批README／更新說明時，tool回覆：

```text
apply_patch verification failed: Failed to read file to update
/workspace/scratch/d6aede0507f0/Descot/docs/NATIVE_PORT_STATE_2026-12-02_ZH.md:
exec-server transport closed
```

其後環境狀態明列unavailable，最小pwd重試回覆：

```text
No usable execution environment is available.
Wait for an environment to become available before using this tool.
```

因此新的source／raw／圖均未提交，最後一批multi-file patch亦未成功，不預設其檔案已寫成。已公開的e2fb772快照與舊凍結結果不受影響。

### 待恢復清單（不是本commit已包含的檔案連結）

- `native_port_state.py`、`native_port_validation.py`、`run_native_port_state.py`、`plot_native_port_state.py`。
- `patches/wisq-native-port-state-v1.patch`、`tests/test_native_port_state.py`、`tests/test_native_port_artifacts.py`。
- `results/native_port_state_2026-12-02/`：protocol／freeze／journal／summary／timing／artifact_hashes／default_reference_checks；artifacts內167份raw。
- `archives/native_port_state_2026-12-02.zip`及local archive manifest的新entry。
- `docs/NATIVE_PORT_STATE_2026-12-02_ZH.md`與`docs/figures/native_port_state_2026-12-02.png`；新圖曾實際產生並視覺檢查。最後的result README／updates／AGENTS更新未成功，須檢查後補齊，不假設存在。
- `/tmp/native-port-20261202-main.log`、`/tmp/native-port-20261202-pretests.log`、`/tmp/native-port-20261202-full-tests.log`、`/tmp/native-port-20261202-artifact-test.log`、`/tmp/native-port-20261202-verify.log`、`/tmp/native-port-20261202-restore.log`。

提交前曾發現新增patch格式設定覆蓋了原有QASM換行保留規則；已恢復原規則，只追加`patches/*.patch -whitespace`以保留unified-diff空白context資料。原source SHA始終相同。**`/tmp/native-port-code-publish.json`是該修正前的中間index／tree稿，不可直接拿來提交；必須重新產生。** 最後本地staged／untracked狀態尚未形成新git commit，遠端未更新為新source版本。

## 恢復後可執行的順序

1. 先確認環境可用，再找上述目錄／新程式／ZIP，不假設workspace還在；重新讀遠端HEAD、AGENTS及最新updates，保留組員新commit。
2. 若檔案仍在，先核對frozen117份runtime hashes及source／plan／新ZIP SHA，確認舊QASM `-text`規則仍在，再做只讀重播：
   ```bash
   cd /workspace/scratch/d6aede0507f0/Descot
   .venv/bin/python restore_results.py
   .venv/bin/python run_native_port_state.py verify
   .venv/bin/python -m pytest tests/test_native_port_state.py tests/test_native_port_artifacts.py -q
   git diff --check
   git status --short
   ```
3. 補上未成功寫入的繁中README／updates、log／verification／publication snapshot；重新建index／tree，提交完整source／patch／167raw／圖／測試與metadata。讀回遠端commit、tree及binary blob比對測試檔案，再宣告完成。
4. 若檔案已被清理，記錄不可恢復項，從實際遠端e2fb772及本交接／對話中的實作重新建立，任何新route／compile另開fresh目錄並分帳；不重造原raw、freeze、elapsed或把重建檔案冒充此ZIP。
5. 完整證據提交前，不將本輪原生state／path門檻寫成已公開通過。之後補protocol／distance資格與可支持操作時間，尋找完整backend支持且有真實不同makespan候選的公開來源，再凍結time-aware對照。此例持平，不調L-turn權重／救seed。

## 精確方法重疊與保留範圍

原DASCOT2311.18042v3的方向端口／criticality搜尋、O3LS2604.15099v1的方向／操作時間、Litinski1808.02892v3的leading-order時間單位均見[既有原文紀錄](../NATIVE_FT_TIMELINE_2026-12-02_ZH.md)。本輪另重新讀[Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6)§3.3／Theorem1、§3.5.5：不同boundary及odd kink可對應CNOT；這些條件與轉彎／lift本身不是首創。只重用既有受限兩slice驗證契約，沒有呼叫其kernel或完整重現Hamada scheduler。TQEC gadgets、composition與physical compiler仍歸原作者。

所有舊canonical／並行候選、無cap基準、Author／One48／Two48／Author+Two分界、完整公開benchmark／含T支援分母及held-out門檻保留。已交簡報與secondary DEM/readout線不變；0newshots，μ=0。
