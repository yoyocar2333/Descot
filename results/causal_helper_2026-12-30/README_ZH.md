# 只看當下的 CX，能避開 S† 占格造成的等待嗎？

**可以，在同一份完整開發電路的 240 種固定分配中，有 12 種各省 1 個助教模型步。** 其中 8 種只需換輔助格，另外 4 種要讓 CX 先走。其餘 228 種持平。兩個原生擺放都維持 96 步。沒有改變任何一條已選 CX 路徑，也沒有更改預設策略。

[事前設計 ee331fc](https://github.com/yoyocar2333/Descot/commit/ee331fc3f3334cb71a4a1cb6c06b6f4b1eee7ba6) · [實測程式及原始封存 096ca73](https://github.com/yoyocar2333/Descot/commit/096ca73245d2a4054446cf3255d60a094d02df8f) · [摘要](summary.json) · [路徑及完整事件](raw.jsonl.xz) · [上一輪的離線下界](../placement_windows_2026-12-29/README_ZH.md)

## 從擺放到完整執行時間

沿用 [QASMBench error_correctiond3_n5](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/small/error_correctiond3_n5/error_correctiond3_n5.qasm)。每塊板固定原本 5 個位置，窮舉 5! 種邏輯位元分配。每次比較都在同一塊板、同一分配與相同保留格上進行。Compact 為 7×5，保留 10 格。SquareSparse 為 9×9，保留 16 格。兩塊板的資源不同，分開判讀。

每列 120 次編譯。步數取完整事件圖最後完成時間的平均，編譯時間取各次 wall／CPU 的中位數。勝／平／負以同分配的原生搜尋接既有助教時鐘為基準。三組都直接回傳自己的排程，沒有事後挑最佳。

| 板形 | 策略 | 平均 time step | compile wall (ms) | CPU (ms) | 勝／平／負 | 達到已證下界 |
|---|---|---:|---:|---:|---:|---:|
| Compact | 原生＋既有時鐘 | 96.767 | 35.104 | 35.091 | 基準 | 108/120 |
| Compact | 只換格 | 96.700 | 35.977 | 35.980 | 8／112／0 | 116/120 |
| Compact | 換格或讓路一次 | 96.667 | 36.662 | 36.572 | 12／108／0 | 120/120 |
| SquareSparse | 原生＋既有時鐘 | 96.000 | 50.822 | 50.608 | 基準 | 120/120 |
| SquareSparse | 只換格 | 96.000 | 51.888 | 51.888 | 0／120／0 | 120/120 |
| SquareSparse | 換格或讓路一次 | 96.000 | 48.080 | 47.580 | 0／120／0 | 120/120 |

Compact 對原生有 9 個 97 → 96、3 個 99 → 98，另有 71 個 96 → 96 與 37 個 98 → 98。允許讓路相對「只換格」再多 4 勝 116 平 0 負。即使消除了全部可消的 1 步等待，仍有 40 組因 CX 之間無法並行而至少要 98 步。這給出了路由與擺放的分工。想再動這 40 組，就要另測改變邏輯位元分配的代價。

原生分配按 q0 至 q4 排列。三組各只量一次，下表逐筆列出，不能推斷編譯加速。SCMR 指另外重現的原生 unit-time 路由，沒有把 slots 換算成模型步。

| 原生 placement | SCMR slots | 模型步（原生／換格／含讓路） | compile wall (ms，同順序) |
|---|---:|---|---|
| Compact [8,22,26,10,12] | 48 | 96／96／96 | 45.599／47.477／81.365 |
| SquareSparse [20,38,56,60,40] | 48 | 96／96／96 | 67.033／48.956／52.072 |

## 改動在哪裡

沿用 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) 的 mapping、sim_anneal_route、列舉／SA、criticality 和 route_gate。隔離 worktree 依序套用既有 [trace](../../patches/wisq-native-trace-v1.patch) 和 [TA 時鐘](../../patches/wisq-native-ta-cost-v1.patch) 共 32 行新增。本次只在 [TileClock.local 的暫存副本](local.patch)插入兩行，呼叫 [S† 選格](helper.py)。原模組、原生 reward 和所有舊結果不動。One48／Two48 及既有 Author+Two 觀察均未重測。

1. 只在 S† 已就緒、有空閒 Z 鄰格，且原生前沿恰有一個已滿足相依且不共用資料位元的 CX 時介入。其餘維持原規則。H 已完成的 X/Z 交換、資料位置、保留格及現行鎖均生效。
2. 依原次序逐一假設某個鄰格被占用，在拋棄式 mapping 上用原生 Dijkstra 試走控制端 Z 到目標端 X。第一格可通就不換，否則用第一個可通的空格。若全不通，「只換格」仍用原格。
3. 「含讓路」僅在全不通且不占輔助格時 CX 可通的情況，讓 S† 放棄此次啟動。當下 CX 真正啟動後，S† 等到有空格立即執行，不得再主動讓路。讓路一次不等於固定等一步。沒有看未來路徑、已證下界或特定來源編號，也沒有增加延遲分數。
4. [獨立查核](phase_audit.py)從每次決策之前的事件還原相依、H 奇偶及完整占格，用座標 BFS 核對試走長度與不可達性，並查真正啟動時的路徑。原生控制先單獨跑完並保留。每組同樣不加 cap，允許原本合法的並行。

**兩個實際例子**（以下編號僅定位紀錄）。在 [12,22,8,26,10]，S† 原占格 9，使 CX 必須等一個步。改占 11，CX 可同步走 [23,16,9]。在 [22,8,12,26,10]，CX 必須同時經過 9 和 11。讓 CX 先走 [9,16,17,18,11]，S† 再和下一個 CX 共用同一段時間。兩例都從 97 降到 96，49 條 CX 路徑逐條不變。

## 公平性、可重現性與限制

- [設計](design.json)固定 seed 1，字典序遍歷，每個分配循環切換三臂執行順序。先跑 240 對 unmodified／patch-off 的 unit 模式，核對完整路徑、計數、RNG 與兩個原生 hash。再串行編譯 720 次，240 組全收，拒絕 0。每臂各一次完整編譯，1 CPU 秒、5 wall 秒為回傳後驗收上限，driver timeout 300 秒、模型守衛 10,000 步。超額、控制或驗證不符就停，不換 seed 或刪例。
- 同板同分配的三臂實選路徑、front trace 與原生 order 評估數均一致。Compact 各評估 6,208 次，SquareSparse 各 6,000 次。另付的試走次數分別為 0／252／256 及 0／240／240，計入編譯。總 route_gate 次數含原本時鐘的可行性檢查，會隨等待改變。相同上限和 order 數不保證相同 CPU 消耗。這是占格規則消融，沒有做候選池換分數。
- [執行與重播](run_helper.py)計時從完整 QASM 解析至建好完整事件，含搜尋與試走，不含匯入、既定分配、檔案讀寫和獨立驗證。各臂 timing 中 native_routing_exclusive_s、scorer_s、helper_s、lowering_s、other_s 合計為 compile_wall_s。helper_s 是試走與選擇，driver_inclusive_s 及 native_clock_s 已包含子項，不再加總。unit 核對另花 5.052 秒，獨立驗證另花 17.595 秒。每列 raw 為板形、分配、unit 及三臂。clock 或 search 的字串 native 表示與同列原生內容完全相同。
- 每份完整電路保留 49 CX、62 H、2 S†、1 id、5 量測與所有經典輸出。獨立驗證 119 個操作、相依、五個資料生命期與等待、所有路徑及輔助格租期、10 個帶符號 Pauli 生成元與 32 個精確理想輸出機率。這是同一已見來源的開發資料。保留[既有七份來源支持與拒絕紀錄](../ta_complete_2026-12-09/support.json)。本增量限定靜態位置、H 交換邊界，沒有另發 Move、Rotate、T 或回授。不支援的閘會拒絕，沒有替換或刪除。
- [助教成本表](../../ta_cost/profile.json)假設 CX 兩步、S† 一步、H 和量測零步。只在該模型及固定位置範圍判定下界。SCMR 只描述原生路由，尚未以實際 lattice-surgery 協議或 physical coded circuit 校準。LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns 與實體時間均為 null。bend 只計路徑內方向改變。μ = 0，0 new shots，沒有 DEM、Monte Carlo 或解碼。
- 方法對照沿用 [DASCOT v3 §4 與 Algorithm 3](https://arxiv.org/pdf/2311.18042#page=15) 的順序搜尋與互斥路徑。[O3LS v1 Fig. 4](https://arxiv.org/html/2604.15099v1) 可調整位置、朝向，[Hamada 等 v6 §3.5.4](https://arxiv.org/html/2401.15829v6) 會前瞻並選路。本次只測當下的單一 CX 與輔助格競爭，未與兩者的完整 artifact 做同資源比較，亦不主張前瞻首創。[Litinski，Quantum 3, 128，第 3 頁](https://doi.org/10.22331/q-2019-03-05-128)的近似時間尺度不提供本表的精確換算。

## 重播

從 repository 根目錄用 CPython 3.12.16、[固定依賴](../../requirements-lock.txt)及相鄰的乾淨 `../external/wisq`，沿用[安裝說明](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)。原始碼、來源、profile、舊協議與程式雜湊見 [manifest](manifest.json) 和 [design](design.json)。

```bash
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
V=.venv/bin/python
W=results/placement_windows_2026-12-29
H=results/causal_helper_2026-12-30
"$V" "$W/experiment.py"
"$V" "$W/isolate.py"
"$V" "$H/run_helper.py"
"$V" -m pytest -q "$H/test_helper.py" "$W/test_windows.py"
# 另選全新目錄才重新編譯，耗時可不同
fresh=$(mktemp -d)
"$V" "$H/run_helper.py" --run "$fresh/out" "$fresh/wisq"
"$V" "$H/run_helper.py" --replay "$fresh/out"
```

首次讀回只有兩個原生 sites 的 tuple 與 JSON 陣列型別不符。正規化後逐欄相同。合跑時發現與 12/15 的 audit 同名，已改為 phase_audit。以 [readback.json](readback.json) 綁定實測及修正後兩版程式，原始封存、計時與摘要未改，也未重跑取代原值。已重播整批。依[上輪兩組測試指令](../placement_windows_2026-12-29/README_ZH.md#重現與下一步)於第一組加入本輪 test_helper.py，分程序共通過 232＋21 項，未跑全庫。

**下一步**　用同一板形與原五格，在原生 mapping 的交換鄰域中凍結不讀離線下界的平手判準。對完整 120＋120 組保留不交換與等預算原生對照，另計擺放成本，檢驗能否減少仍需 98 步的分配及是否傷及已達 96 步的分配。只作開發，不拿此來源當未見評估。
