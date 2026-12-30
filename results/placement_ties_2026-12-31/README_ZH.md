# 原生擺放評分相同時，先試走兩個 CX 有幫助嗎？

**有助於修正受限的起始分配，兩個原生起點本來就夠好。** 在 Compact 上，同一塊板、同一組資料格，允許編譯器先交換一對邏輯位元，就能讓 40 個原先需要 98 步的分配都在 96 步完成。其餘 80 個及 SquareSparse 的 120 個全平。使用 H 後的實際邊界比只看初始方向少改 24 個分配，卻沒有再省步數。增加的編譯成本明顯，**保留原生預設**。

[事前凍結 9cc21a4](https://github.com/yoyocar2333/Descot/commit/9cc21a4b2ad8c85153d9f05d77916b4566a6dec3) · [設計](design.json) · [程式](run_ties.py) · [摘要](summary.json) · [逐次試走、選擇與計時](trials.jsonl.xz) · [完整事件及原生排程](events.jsonl.xz) · [環境與程式雜湊](manifest.json)

## 量到多少？

只用一份已見的 [QASMBench error_correctiond3_n5](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/small/error_correctiond3_n5/error_correctiond3_n5.qasm)。在兩個原生板形上各列舉五個既有資料格的 120 種分配。Compact 為 7×5，固定保留 10 格工廠。SquareSparse 為 9×9，保留 16 格。只在板內配對。原生起點包含在分母中。這是一次開發研究，未取用未見家族，不能把起始分配當成獨立電路。

下表是事前指定的主比較。兩邊都允許 S† 對 CX 讓路一次（yield_once）。步數是 120 個完整事件圖完成時間的平均。編譯 wall 與 CPU 是包含擺放在內的中位數，單位 ms。勝／平／負相對同起點、同時鐘的原生退火 sa。最後一欄是另外重現的 unit-time 排程分布。

| 板形 | 擺放 | 平均 TA 步 | wall | CPU | 勝／平／負 | 改分配次數 | SCMR 48／49 slots |
|---|---|---:|---:|---:|---|---:|---:|
| Compact | stay | 96.667 | 35.997 | 35.985 | 0／120／0 | 0 | 56／64 |
| | sa | 96.667 | 38.959 | 38.952 | 基準 | 0 | 56／64 |
| | box | 96.667 | 39.518 | 39.511 | 0／120／0 | 0 | 56／64 |
| | fixed | 96.000 | 67.764 | 67.754 | 40／80／0 | 64 | 120／0 |
| | xz | 96.000 | 70.674 | 70.656 | 40／80／0 | 40 | 84／36 |
| SquareSparse | stay | 96.000 | 37.375 | 37.367 | 0／120／0 | 0 | 120／0 |
| | sa | 96.000 | 37.415 | 37.408 | 基準 | 0 | 120／0 |
| | box | 96.000 | 41.666 | 41.657 | 0／120／0 | 0 | 120／0 |
| | fixed | 96.000 | 71.086 | 70.423 | 0／120／0 | 0 | 120／0 |
| | xz | 96.000 | 72.463 | 72.455 | 0／120／0 | 0 | 120／0 |

- **同候選消融。** 在 Compact，box 沒有改動。fixed 把起點的 64 個「找不到搭檔」都換掉，輸出 56 種不同分配。xz 只換 40 個，輸出 80 種。兩者逐對比較 120 平。少改 24 個代表保留了更多原有的邏輯對應，沒有省下運行中的 Move 或 Rotate。相對 sa，xz 平均少 0.667 步，wall 中位數多 31.715 ms。
- **原生起點。** 依 q0 到 q4，Compact 為 [8,22,26,10,12]，SquareSparse 為 [20,38,56,60,40]。全部方法、兩種時鐘都不換，都是 48 SCMR slots、96 TA 步。主比較 sa → xz 的 wall 分別為 32.910 → 52.553 ms、32.496 → 61.758 ms，各只量一次。
- **取消讓路與輔助格改選的對照。** 用既有 native 時鐘，Compact 的 sa → xz 為 96.767 → 96.125 步、37.633 → 68.883 ms。34 組 98 → 96、3 組 98 → 97、3 組 99 → 97，其餘 80 平。fixed 同為平均 96.125 步，66.560 ms，對 sa 為 41 勝 76 平 3 負，含 3 個 96 → 97。xz 對 fixed 為 3 勝 114 平 3 負。SquareSparse 全平，sa → xz 為 39.395 → 69.513 ms。未依結果切換策略。

## 同為 49 slots，為何一個要 98 步，另一個只要 96 步？

實際事件取自 Compact 的 yield_once。起點 [8,12,10,22,26]，xz 在編譯時交換 q0 與 q2 的指派，得到 [10,12,8,22,26]。下列 ID 只用來查找事件，並未寫進選擇規則。時間是左閉右開的助教模型步，路徑只列中間格。

| CX | 原起點的時間及路徑 | 交換後的時間及路徑 |
|---|---|---|
| #93 | [82,84)　19→18→17 | [82,84)　19→18→17→16→15 |
| #94 | [86,88)　9→16→17→18→11 | [82,84)　11 |
| #98 | [84,86)　25→18→11 | [84,86)　25→24→23→16→9 |
| #101 | [88,90)　19→18→17 | [86,88)　19→18→17→16→15 |

q2 上串接 48 個 CX，每個 2 步，至少 96 步。依[先前的固定位置證明](../placement_windows_2026-12-29/README_ZH.md)，唯一額外的 CX #94 只能與 #93、#98 或 #101 重疊。原分配三個都不通，交換後 #94 只需空格 11，就能與 #93 並行。#93 的路徑反而較長。兩個分配的原生 unit-time 都是 49 slots。這也說明不能直接把 slots 乘二，或給每個轉彎任意延遲。舊分配的 98 步下界仍然成立，交換後才適用另一個下界。

## 原生 DASCOT 改了哪裡？

沿用 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) 的分層、重疊計分、退火、原生 routing driver、列舉／SA、criticality reward 和路徑搜尋。只在隔離 worktree 的 [phased_graph.sim_anneal](mapper.patch) 回傳前加選用的 resolve 函數，預設關閉。路由端沿用既有 [trace](../../patches/wisq-native-trace-v1.patch) 與 [TA 時鐘](../../patches/wisq-native-ta-cost-v1.patch)。One48、Two48、Author+Two 均未重跑或改名。

1. **為何平手？** 完整 QASM 送入原生 build_phased_connectivity_graph_fast，78 層中 29 層沒有 CX，49 層各有 1 個。依 [controls.json](controls.json)，兩個原生擺放的重疊成本 B 均為 0。再逐一檢查全部分配，B 也都是 0。因此原生退火在起點停止。單看 CX 的深度是 48，與原生分層及 SCMR slots 分開記錄。
2. **如何破平手？** [placement.py](placement.py) 先沿量子線及量測輸出建立完整相依關係。對每一對彼此不相依的 CX，暫時不排其他操作，保留資料格與工廠格，用原生 try_order 試兩種先後。任一順序讓兩條路徑同時成立，就在兩個 CX 間連邊。比較 B 較小者，平手時選最大匹配數較大者，仍相同就取第一個。用匹配避免同一個 CX 重複計數。這只是局部可並行的證據，不保證全電路能同時實現這些配對。
3. **公平比較。** stay 不換，sa 從指定分配跑原生退火。box、fixed、xz 在退火後看相同 11 個候選，依序是原解和按邏輯位元編號排列的 10 個單次交換。box 只看 B，fixed 以初始邊界試走，xz 依兩端各自執行前的 H 奇偶試走。完整排程一律按實際 H 翻轉邊界。選擇時不讀歷史事件、下界或計時，也不從已編好的排程擇優。
4. **兩套時鐘。** native 是原生搜尋接既有助教成本模型。主比較 yield_once 另沿用[上輪即時 S† 選格與讓路一次](../causal_helper_2026-12-30/README_ZH.md)。兩邊都用同一時鐘比較擺放，避免把讓路效果算給 mapper。兩種時鐘均不加並行上限。

## 驗證範圍與重現

- 來源保留 49 CX、62 H、2 S†、1 id、5 次末端量測與全部相依。Qiskit 解析沿用 LEGACY_CUSTOM_INSTRUCTIONS，確認 id 保持原名。此例沒有 T、回饋或條件校正。局部評分器限上述閘集，拒絕超出範圍的輸入。既有來源支援與拒絕統計不變。
- [助教模型](../../ta_cost/profile.json)中 H 為零步並交換 X/Z，CX 從控制 Z 到目標 X，中間至少一格，所有占格維持兩步。S† 占一個空 Z 鄰格一步。量測為零步。完整排程核對所有資料生命期、等待、輔助格及工廠保留區間，無執行期 Move／Rotate。這是靜態位置模型，沒有實作這份排程的實體晶格手術。LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns、physical makespan 均為 null。μ=0，0 new shots，未執行 Monte Carlo 或解碼。
- 先在乾淨及關閉補丁的 wisq 重建兩組原生擺放、240 對 unit 路徑、計數及 RNG，核對兩個既有排程 hash。mapper seed 1001，routing seed 1。每一分配輪換十組次序，單程序逐一實編一次。搜尋參數、停止規則與檔案 SHA-256 見設計。driver 300 秒、模型 10,000 步保護。內層 CPU／wall 上限 1／5 秒，計入整體 2／6 秒。皆為回傳後驗收，非等量消耗或逾時中斷。2,400 次通過、0 拒絕，整體單次最大 CPU 與 wall 均低於 0.330 秒。沒有重抽或重跑取優。
- 編譯含擺放、解析、原生路由、評分與事件建立，排除匯入、工作樹建置、對照重現、獨立驗證與歸檔。逐次記錄秒數。placement_score_s 已含在 placement_s 內，route_and_clock 另列 native_routing_exclusive_s、scorer_s、lowering_s、helper_s 和其他耗時。單次計時只描述此環境。
- [獨立讀回](check_ties.py)以 BFS 驗證試走路徑、端口、占格及不可達性，另以窮舉查核匹配和穩定選擇。計時結束後才按板形、輸出分配與時鐘合併相同紀錄。480 份事件逐一核對前次封存、邏輯憑證、最終量測、供應格與模型時間，2,400 列以事件和排程雜湊連回這些紀錄。下界只用於事後查核。其餘結果含所有轉移及原生起點的單次紀錄見摘要。

在 repository 根目錄用 CPython 3.12.16、[固定依賴](../../requirements-lock.txt)與相鄰的乾淨 `../external/wisq`，參照[安裝說明](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)。

```bash
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
V=.venv/bin/python
N=results/placement_ties_2026-12-31
H=results/causal_helper_2026-12-30
W=results/placement_windows_2026-12-29
"$V" "$H/run_helper.py"
"$V" "$N/run_ties.py"
"$V" -m pytest -q "$N/test_ties.py" "$H/test_helper.py" "$W/test_windows.py"
# 另用全新目錄才重新實編，計時會有差異
fresh=$(mktemp -d)
"$V" "$N/run_ties.py" --run "$fresh/out" "$fresh/wisq"
"$V" "$N/run_ties.py" --replay "$fresh/out"
```

本輪已重播舊時鐘和新封存。[兩組回歸指令](../placement_windows_2026-12-29/README_ZH.md#重現與下一步)在第一組加上 test_ties.py 與 test_helper.py，分程序通過 242＋21 項，包含 10 項新測試，未跑全庫。

## 方法依據與下一步

[DASCOT v3 §4](https://arxiv.org/pdf/2311.18042v3) 已有交換鄰域、端口及順序搜尋。這裡測的是退火完成後，B 平手時用相依圖配合路徑判斷。[O3LS v1 §III-C](https://arxiv.org/html/2604.15099v1) 已討論方向和操作時間，[Hamada 等 v6 §3.5](https://arxiv.org/html/2401.15829v6) 已用前瞻及三維路由。[Litinski, Quantum 3, 128 (2019)](https://doi.org/10.22331/q-2019-03-05-128) 的 tile 與時間尺度有其協議前提。除固定的 wisq 外，本輪未重現其他方法的同資源實作，無法據此排序或宣稱首創。

下一步先凍結跨已見完整來源的測試，在有非零 B、原生退火會移動的電路上，檢查增益是否仍存在。維持原生、只看 B、固定方向及 H 後方向四者的區分，完整保留無可配對、拒絕與退步的案例。另列擺放時間，避免把少改分配當成節省運行步數。未見驗證仍需事前按來源家族隔離。
