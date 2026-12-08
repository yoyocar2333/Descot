# 助教指定成本：原生 DASCOT tile 時間模式

[回結果總覽](../README.md) · [原碼導覽](../../docs/README.md)

依本次使用者提供的助教成本表，已在 pinned DASCOT 上新增可選成本模式。完整公開 **QASMBench `qec_en_n5`：33 time steps，compile time 0.008977087999937794 s**。30 個原操作（14H、10CX、1T、5量測）與5個 classical outputs 全部保留，沒有刪T／取kernel／重寫來源。

## 改在哪裡

| 原 DASCOT | 本次改動 | 位置 |
|---|---|---|
| 原 `sim_anneal_route` 逐 SCMR slot 選可並行集合 | 可選 `tile_clock=None`；full-source ready／跨step占用進入 front；launch後Commit推進一格；尾端等待全部原操作完成 | [TA patch](../../patches/wisq-native-ta-cost-v1.patch) |
| `route_gate` 固定 control vertical／target horizontal ports，原 Dijkstra | 新模式只更換當前XZ合法端點、移除跨step占用；T沿原Dijkstra路徑接實際factory端點。Dijkstra與最短路徑目標沿用 | 同 patch，`route_gate` |
| `try_order` 逐原生order試排 | 每個候選使用獨立magic-state分配帳，同一候選不可重複使用一顆；候選試排不消耗真實供應 | 同 patch，`try_order` |
| enumeration／SA／criticality／mapping | **沿用，沒有替換搜尋器、增加lookahead／L-turn reward** | 原wisq `best_realizable_set_found` 等函式原AST未變 |
| 原 routing projection | 全來源DAG／零成本gate／量測依賴、全部data lifetime、準備與運送／事件／資源驗證 | [model.py](../../ta_cost/model.py)、[profile](../../ta_cost/profile.json)、[獨立檢查](../../ta_cost/verify.py) |

固定 [wisq97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)。新隔離 working copy **只先套原trace patch，再套TA patch**；不要同時疊舊port-state patch（它的oriented profile原本僅支持CNOT）。TA patch加17行；連trace合計32行，只改上述三個原函式。外接event model集中於`ta_cost/`；這是原生路由擴充，並非聲稱全部模組都是作者原碼。

兩次原生unit-time control：原碼與新patch關閉模式，皆對上既有完整hash `4b84068dda646baf8c19c05a4b652abbb48085d5e5469ac6961034824d94b9d0`；selected paths、orders、gate calls與最終Python／NumPy RNG亦一致。[原control](original_unit_time.json)／[關閉control](patched_off_unit_time.json)。其11個原SCMR slots與新33個TA time steps是不同量，不能算退步比例或收益。

## 成本表如何落實

| Action | time step | 實作條件 |
|---|---:|---|
| CNOT | 2 | control Z→target X，至少一格空的中間tile；兩data端點與全path連續占2步 |
| T、T† | 1 | 只在data Z邊鄰接已準備magic state時注入並消耗；遠端magic必先Move，不能免費跨path |
| 準備magic state | 10 | cold factory依ready T需求啟動，準備時持續占factory；完成後state留存至使用 |
| S、S† | 1 | data Z邊有空tile，兩格完整占1步 |
| H | 0 | 原source H即時交換XZ；與identity Rotate分開 |
| Move | 1 | 每次相鄰一步、目的tile空，兩格均占用；magic運送逐步保留中間footprint |
| Rotate | 3 | 一格空的相鄰helper，連續占3步，完成才交換XZ；只在無可行原生route／S時作feasibility recovery |
| Commit | 1 | 共用clock前進一格，**不在duration之外再附加一次費用** |
| X、Y、Z、init、measure、release | 0 | 保留source IDs與全部quantum/classical predecessors；目前terminal readout，不支持feedback就拒絕 |

額外宣告：初始Z垂直／X水平；fixed board9×9、全部5data patches與原凍結mapping、16個原生factory sites，無額外cap。未準備的factory不會憑空供T；本例只需要準備一顆。T運送保守保留完整corridor與data patch直至注入完成，逐Move的footprint另存。Data Move是明確API，沒有自動加入移動optimizer。這些是公開的**TA tile模型政策**，不是已實作physical注入／蒸餾／動態校正電路；T primitive按表假設正確的理想注入／frame處理，相關physical校正時間仍待protocol。沒有把T替換成S。

## 本次實測與計時

| 項目 | 結果 |
|---|---:|
| TA完整makespan | **33** |
| 來源與完成 | 30／30操作、5／5量測 |
| 非零動作 | magic準備10＋2次Move各1＋T1＋10CX各2＝33 |
| 原生新模式launch fronts | 11 |
| H／S／identity rotation／data Move | 14／0／0／0；後三者有契約測試，不冒充本應用已使用 |
| compile wall seconds | **0.008977087999937794** |
| frontend | 0.005067458999974406 s |
| 原生driver（含model） | 0.0037063900001612637 s |
| time-model／lowering（含feasibility probes） | 0.0025145429997337487 s |
| 原生search inclusive | 0.001191847000427515 s |
| scorer | 0 s：本例各front singleton，原native shortcut不呼叫score |
| calibration／physical compile／MC／decode | 各0 s，未執行 |

`compile time`從QASM parsing開始，涵蓋完整DAG admission、model initialization、原生search／event lowering及結果ledger構造；不含imports、安裝／git、兩次control、檔案寫入與獨立verify。這是warm-import單次wall observation，當時共用host與另一程序的software regression；不是獨占CPU／同CPU方法比較，不以毫秒數宣稱加速。Nested counters不可再相加成總時間。

[summary](summary.json)、[完整native paths／觀測／counts](native.json)、[完整事件／reservations／lifetime／protected idle](timeline.json)、[分段timing](timing.json)、[獨立驗證](verification.json)均可追。全5data從0到33存活，未參與某gate的等待不省略；廠房位置整段保留。未把TA steps換成QEC rounds、Stim TICK、H layers或template block-z，這些轉換填null。

**3 new research native routes**（原control、patch-off、TA模式各1）；0 physical compilations、0 noise／DEM／Monte Carlo／decode、**0 new shots**，μ=0。Ideal／noisy／DEM hashes、counts／CI均null。這是必要的成本模型與完整含T來源示範，沒有比較新的selector收益、FT error或新穎性；既有physical支援3／10與全部拒絕分母保持原狀，新model admission另記，不把含T模型成功當physical支援。

## 重現與固定版本

Python3.12.16、原`requirements-lock.txt`固定依賴。原始來源hash、完整program、原mapping／layout、seed1、native參數／300s停止、model10000-step上限、程式／profile／原碼與patched router hashes，皆在run前寫入 [protocol](protocol.json)／[freeze](freeze.json)。原source revision為[pnnl/QASMBench357b942396d5c2b7cbc1c229c585a6ef5ccaebac](https://github.com/pnnl/QASMBench/tree/357b942396d5c2b7cbc1c229c585a6ef5ccaebac)，上游`small/qec_en_n5/qec_en_n5.qasm`；沿用[原完整來源manifest](../../benchmarks/public_2026-11-02/manifest.json)，本次source bytes SHA256 `d7b95967326b65050c5e645c180f2361f8cb3513dae7936de0e0cf53a63fec58`，未重新下載不確定版本。來源已曝光，僅development；未開封held-out。

```bash
# 核對snapshot／舊runtime與已存事件，不執行新search／compile／sampling
.venv/bin/python results/ta_cost_2026-12-09/verify_snapshot.py

# 從原native副本重做；務必使用新的OUT與隔離worktree，不覆寫本批
.venv/bin/python -m ta_cost.run --prepare /tmp/ta-reproduction --worktree /tmp/wisq-ta-reproduction
.venv/bin/python -m ta_cost.run --run /tmp/ta-reproduction
.venv/bin/python -m ta_cost.run --verify /tmp/ta-reproduction
```

13項新契約測試覆蓋：native原搜尋AST、CNOT2與H0/DAG/量測、原並行候選、cold magic10／T與T†供應耗用／逐格Move、每候選獨立供應、S／S† Z邊、真Rotate3、data Move1更新位置、跨step占用／非法端點拒絕、限時不完整結果拒絕、unsupported／feedback／inactive data拒絕及raw篡改拒絕。[完整回歸428測試一次通過](tests.log)（311.42s）；新測試不呼叫量子sampler，舊suite仍含其既有p0／確定性軟體fixtures，不計入研究shots。本輪未額外instrument軟體sample次數，不把舊次數當本輪實測。137個本地文件連結通過、舊protocol中135個runtime hashes全數未變，見[檢查總帳](checks.json)。封存hash見[SNAPSHOT](SNAPSHOT.json)；post-run reader只重播已存clock／事件，不新增route／compile／sampling。初期測試fixture缺architecture與錯誤測試path已在freeze前修正，未啟動研究sampling或替換研究seed。

## 參考與未確認部分

- [DASCOT2311.18042v3](https://arxiv.org/html/2311.18042v3)及上述pinned原碼：原生dependency-aware routing與固定端口是沿用；本輪重讀原碼，HTML只提供前半，PDF本輪工具讀取失敗，沒有聲稱重讀完整38頁。
- [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1)，II-B／III-C，2026-04-16：已有方向／移動／旋轉與loose scheduling；本輪查核原文rotation3的成本背景，未執行其artifact或重現方法。TA的整張表仍以使用者指定為準，不把各值全歸因O3LS。
- [Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3)，rules與AppendixA，2019-02-03：本輪原文核對鄰格move與tile time規則；文中time step約d cycles非精確等號，不能直接轉成本表的QEC/ns。已知orientation／tile scheduling均非本組首創；其他方法重疊及artifact缺口沿用[文獻ledger](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)。

採納這個成本／狀態介面；本輪不調weight、seed、layout或刪更好的並行方案。下一步是在相同profile／layout／資源與事前凍結預算下檢驗必要的完整來源比較，原未完成physical／公平比較門檻保留。舊程式、凍結結果、同學分支、showcase／簡報不改。
