# 同學五份補件已收到：報表可重建，模型重播保留兩個差異

本次依使用者通知重新核對遠端。五份補件在 **`dev/plan1202` [eed8107](https://github.com/yoyocar2333/Descot/tree/eed8107d0e657193f33a99edc1e7462d265ec260)**；`exp/xz-aware-tactical`仍為原[55d85e4](https://github.com/yoyocar2333/Descot/tree/55d85e4385d5ebb3f6f455d96f97e97910079192)。已以兩個固定commit建立隔離組合副本，沒有修改任一同學分支。

**更新判定：先前「缺四份QASM及Pure2補充JSON」的檔案可取得性阻擋已解除。原四方報表的JSON與Markdown可逐byte重建。四份新來源的8個模型排程皆完成，Throughput四例全數重現，Compact有兩個差異，保留原結果並記錄未確認原因。** 先前[審查](PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md)針對55d85e4單一快照的缺件紀錄保留為歷史，不再把這五檔當作尚未收到。

## 檔案與路徑核對

| 補件 | 實際遠端路徑 | 本輪處理 |
|---|---|---|
| qft_n16 | `clean/benchmarks/qft_n16.qasm` | 原byte／CRLF保留，固定hash |
| ghz_n20 | `benchmarks/ghz_n20.qasm` | 與其他來源目錄不同；僅在隔離副本加byte-identical alias至`clean/benchmarks/` |
| adder_n28_clifford_t | `clean/benchmarks/adder_n28_clifford_t.qasm` | 原byte保留，固定hash |
| random_clifford_t_n32 | `clean/benchmarks/random_clifford_t_n32.qasm` | 原byte保留，固定hash |
| Pure2四例補充 | `recycle/pure2_missing4.json` | 用於原報表的資料讀取，不冒充原baseline重新執行 |

同分支還有mixed_dense_n16修改，核對是CRLF／LF差異，normalized內容相同。本輪保留原XZ版本，未悄悄換掉前次十份來源。所有origin commit／原路徑／alias及SHA256在[protocol](../reviews/xz_supplement_2026-12-03/protocol.json)。`exp`分支本身仍未包含補件；「可重建」指這個明示的跨分支組合副本，不是假稱補件已merge。

## 本輪新增8次模型重播

沿用前次已凍結的兩個config：Compact=`move_plus_freemove,compact_quad,center_width=1`；Throughput=`move_plus_freemove,quad_island,center_width=3`，flags皆default。原code／parser維持55d85e4，先凍結再對四個新增來源各執行一次，沒有改flag／seed／source去配合表格。

| 來源 | Compact：原表→本輪ticks | Throughput：原表→本輪ticks | Parsed DAG完成 |
|---|---:|---:|---|
| qft_n16 | **119→122** | 121→121 | 兩組均完成 |
| ghz_n20 | 12→12 | 9→9 | 兩組均完成 |
| adder_n28_clifford_t | **44→43** | 30→30 | 兩組均完成 |
| random_clifford_t_n32 | 51→51 | 41→41 | 兩組均完成 |

新8組中6組的全部共同metrics（grid／tiles／ticks／rotation／free/pure moves／turns／volume）吻合；兩個Compact差異連同完整events／snapshots皆保存。QFT相較原表多3ticks、adder少1tick，沒有只留下較好的那一列。前次20組仍保留，因此**目前28個Compact／Throughput設定均有實際重播紀錄，26組表列metrics吻合、2組不同**，不是本輪重新跑了28組。

Config由handover與code推定，原ablation runner的逐run source／完整flags／環境／hash manifest尚未提供；因此差異原因未定，不能直接判定原結果錯誤，也不能宣稱全部14來源的模型數字已完全重現。下一個可追溯性需求是這兩例當時的精確run manifest，已不再是索取這五份檔案。

## 原報表已成功重建，與真正重跑基準分開

在隔離副本執行原`build_final_deliverable.py`的**未修改`load_data`與`write_reports`**，14來源×四欄的`final_4way_summary.json`及`FINAL_4WAY_COMPARISON.md`都與55d85e4原檔逐byte相同。這證明補件足夠支援原數據／文字組表；沒有重跑Pure2／MiniFlash，也未新增圖表或把較新的模型重播結果覆蓋進舊報表。

環境固定Python3.12.16；模型僅stdlib，原報表函式另外使用已安裝且在protocol固定的NumPy2.3.5／Matplotlib3.10.8，未修改主研究lock。兩個原函式的data／文字重建不執行繪圖，也不建立PPT。ZIP-only冷還原後可再次核對來源hash、8份raw completion、保留的兩個差異及原報表byte一致性，0新scheduler calls；log保留。

## 對接建議的實際更新

**維持局部介面對接，檔案阻擋已解除。** 不需要再索取這五檔；使用固定XZ code＋dev補件即可交換候選及state／trace。原先的其他科學門檻不因補件自動消失：

- Parser仍略過原始量測（本次QFT16、GHZ20、random32個量測）；adder來源未含量測，完整unitary／frame／protocol也尚未驗證。Parsed DAG完成不等於完整FT來源資格。
- `0-tick CX+move`／rotation中間footprint／T供應、frame及classical依賴仍要以實際backend協議資格化。
- 原Pure2比較的來源設定／completion與固定layout／資源／CPU尚未對齊；前次兩個未完成current-Pure2回傳值及guard紀錄不變。報表組裝成功不替代baseline執行驗證，也不使38.8%成為固定資源FT收益。

下一步優先釐清兩個Compact原run設定，再以完整source IDs／outputs／classical DAG、resource/time-profile hashes與合格事件介面接主線。原Author／Author+Two／One48／Two48、uncapped／更好並行候選及全部既有凍結結果保留，不用重新救seed或大規模參數掃描。

**本輪8次模型scheduler calls、1次原報表數據／文字重建、0 native DASCOT routing／physical compile／noisy／DEM／sampler、0 new shots，μ=0。** 舊20份僅重用，原30＋4探索歷史帳不變；新來源仍只作development，不開held-out或secondary noisy線。

[凍結source／8份raw／原報表及冷驗證入口](../reviews/xz_supplement_2026-12-03/README_ZH.md)。
