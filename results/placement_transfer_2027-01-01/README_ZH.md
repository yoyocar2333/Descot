# 原生退火後，按 X/Z 邊界打破擺放平手，能讓完整電路提早結束嗎？

**保留原生擺放預設。** 在 9 份完整開發電路的 18 組原生起點，加入 X/Z 試走只有 1 勝、17 平、0 負。唯一改善是 Compact 上的 8q-cx25 從 9 步到 8 步。18 組編譯 wall 中位數由 9.08 增至 27.60 ms。特別要驗證的 6 組起始重疊分數大於零的案例，原生退火都已經換過分配，再用 X/Z 選擇都沒有多省一步。

[事前凍結 3ea5a5f](https://github.com/yoyocar2333/Descot/commit/3ea5a5f7c114723cd259cea87b7d274a4b9bf594) · [設計與來源雜湊](design.json) · [實驗程式](run_transfer.py) · [逐組數值](summary.json) · [完整事件、路徑與獨立計時](trials.jsonl.xz) · [獨立驗證](audit_transfer.py)

## 改了原生 DASCOT 的哪一段？

[上輪](../placement_ties_2026-12-31/README_ZH.md)僅測一份更正電路，所有擺放的原生重疊分數 B 都是零。這輪讓同一評分器處理含 S 和 X 的電路，測試它能否在原生退火實際改變分配後再改善結果。只對[舊評分器](../placement_ties_2026-12-31/placement.py)的暫存副本套用[一行准入修改](allow.patch)。新驅動程式保留沒有量測的完整來源，驗證簽名含正負號的 Clifford 變換，也能核對非零 B 和退火輸出的實際位置。

沿用 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) 的架構、分層、退火、路由 driver、列舉／SA、criticality 和路徑搜尋。隔離工作樹使用既有 [mapper 選用回呼](../placement_ties_2026-12-31/mapper.patch)、[追蹤](../../patches/wisq-native-trace-v1.patch)與[助教時鐘](../../patches/wisq-native-ta-cost-v1.patch)。五組都用同一個完整電路時鐘，不啟用額外的 S† 讓路策略。未改 reward，未重跑 One48、Two48 或 Author+Two。

- **stay** 保留起始指派。**sa** 從相同指派跑原生退火。B 統計同一原生層內互相重疊的 CX 外接矩形對數。保存原生回傳成本，也按輸出位置獨立重算，98 組都相符。
- **box、fixed、xz** 共用相同候選集合。先看退火輸出，再依邏輯位元編號列出每一個單次交換。box 只取 B 最小者。另兩組先最小化 B，再挑可配對數最大者，仍平手就保留先出現者。交換只發生在編譯時。原解仍可選，沒有事後用完成時間挑結果。
- **試走** 從完整相依圖取互無先後關係的 CX。保留資料格及工廠格，單獨用原生 try_order 試兩種順序。若至少一種能一起走，兩個 CX 之間就連邊。最大匹配數讓每個 CX 至多計一次。fixed 試走用初始方向，xz 按各端點在該閘前的 H 奇偶決定方向。實際編譯兩組都按 H 翻轉邊界。局部相容不能保證所有配對在完整事件圖上同時可行。

## 原生起點的完整結果

每份來源在各板形各測一次。每格為 **sa → xz 的助教模型步數，括號為編譯 wall 毫秒**。下界取來源相依圖最長加權路徑，忽略空間競爭，只用於事後解釋。4q、8q 是 MiniFlash 的原檔名簡寫，cx25 等字尾不是閘數。

| 完整來源 | CX 數 | 下界 | Compact | SquareSparse |
|---|---:|---:|---|---|
| cat_state_n4 | 3 | 6 | 6 → 6（3.20 → 3.21） | 6 → 6（3.52 → 6.19） |
| hs4_n4 | 4 | 4 | 6 → 6（9.29 → 25.74） | 4 → 4（8.93 → 15.77） |
| error_correctiond3_n5 | 49 | 96 | 96 → 96（32.23 → 72.10） | 96 → 96（40.04 → 178.65） |
| 4q-cx25 | 5 | 13 | 13 → 13（13.88 → 8.54） | 13 → 13（6.52 → 29.47） |
| 4q-cx50 | 8 | 18 | 18 → 18（6.37 → 18.79） | 18 → 18（11.16 → 14.00） |
| 4q-cx75 | 9 | 20 | 20 → 20（8.58 → 16.28） | 20 → 20（5.35 → 12.89） |
| 8q-cx25 | 6 | 8 | **9 → 8（6.72 → 44.61）** | 8 → 8（7.73 → 59.46） |
| 8q-cx50 | 13 | 15 | 21 → 21（9.23 → 150.46） | 15 → 15（14.04 → 189.10） |
| 8q-cx75 | 20 | 23 | 27 → 27（56.54 → 147.75） | 23 → 23（32.12 → 338.77） |

sa 有 14／18 組達到相依下界，包括 SquareSparse 全部 9 組。xz 達到 15／18 組。其餘 3 組 Compact 的 hs4、8q-cx50、8q-cx75 分別有 5、6、2 個 B=0 候選，候選內的 xz 匹配數全都相同，分別為 2、3、7。評分器無法在這些候選中再分高下。高於下界不表示固定資源下必有可行的更短排程。

## 為何能省一步？為何只看 SCMR 會判斷錯？

看 [8q-cx25 原檔](../../1217/pdfs/MiniFlash-main/benchmarks/clifford/random-clifford-8q-cx25.qasm)，保留 6 CX、11 H、7 S 和全部 8 條線。以下取第 50 組（零起算），區間左閉右開。原生與兩個試走策略的 B 都是 0。只改初始指派，沒有實體 Move 或 Rotate。

| 擺放 | SCMR slots | CX #1 | CX #2 | CX #4 | CX #5 | CX #10 | 最後的 S #18 | TA 完成步 |
|---|---:|---|---|---|---|---|---|---:|
| sa 原生 | 5 | [2,4) | [0,2) | [4,6) | [2,4) | [6,8) | [8,9) | 9 |
| fixed 交換 q2、q3 | 4 | [2,4) | [0,2) | [2,4) | [4,6) | [7,9) | [9,10) | 10 |
| xz 交換 q5、q7 | 4 | [0,2) | [0,2) | [2,4) | [2,4) | [5,7) | [7,8) | 8 |

原生分配下，#1 和 #2 分別先走時會用到共同的 21、22 格，兩種試走順序都只能通過一個 CX。xz 將 q5 從 14 格換到 12 格，#1 改走 19→20→11，和 #2 的 25→24→23→22→21 不衝突。這讓下一組 #4、#5 也能一起開始。#2 → H #3 → #5 → S #9 → #10 → S #18 至少要 2+0+2+1+2+1 = 8 步。xz 剛好達標。fixed 雖也少了一個 SCMR slot，#5 卻延到第 4 步才開始，拖慢後續的 S 和 CX。**同樣 4 slots 對應 10 與 8 步**，無法直接換算。

## 同候選集合與起點敏感度

原生起點 k=0 為主。另對每個 n 位元來源將原始指派左移 k=1 到 n−1，形成 80 組敏感度測試。這些是已見來源的相關分配，沒有新增電路或 seed。下表的步數是各組 makespan 加總，僅用於核帳。wall／CPU 是整體編譯的中位毫秒。

| 策略 | 原生 18 組總步數 | wall／CPU | 移位 80 組總步數 | wall／CPU |
|---|---:|---:|---:|---:|
| stay | 423 | 8.29／8.29 | 1926 | 9.02／9.02 |
| sa | 419 | 9.08／9.08 | 1878 | 11.22／11.22 |
| box | 419 | 10.27／10.27 | 1878 | 11.19／11.19 |
| fixed | 420 | 34.93／34.53 | 1858 | 59.61／59.61 |
| xz | 418 | 27.60／27.59 | 1857 | 64.47／64.47 |

勝／平／負以箭頭右側策略耗用較少／相同／更多助教步判斷。前兩列分開看原生退火和追加鄰域，末三列才是相同候選集上的評分比較。

| 比較 | 原生 Compact | 原生 SquareSparse | 移位 Compact | 移位 SquareSparse |
|---|---|---|---|---|
| stay → sa | 3／6／0 | 0／9／0 | 11／27／2 | 0／40／0 |
| sa → box | 0／9／0 | 0／9／0 | 0／40／0 | 0／40／0 |
| sa → xz | 1／8／0 | 0／9／0 | 9／31／0 | 0／40／0 |
| box → fixed | 0／8／1 | 0／9／0 | 10／29／1 | 0／40／0 |
| box → xz | 1／8／0 | 0／9／0 | 9／31／0 | 0／40／0 |
| fixed → xz | 1／8／0 | 0／9／0 | 2／36／2 | 0／40／0 |

- 依**退火前**的 B 分層，sa → xz 在原生 B>0 的 6 組全平，B=0 的 12 組為 1／11／0。移位 B>0 的 29 組為 2／27／0，B=0 的 51 組為 7／44／0。各板形交叉分組、成本及負例見摘要的 original、shifted。
- 移位的 9 勝合計省 21 步，分別來自更正電路 2 勝、8q-cx25 5 勝和 8q-cx50 2 勝。全都與 sa 輸出 **B 同分**。另外 4 組 SquareSparse 雖然 box、xz 都能再降低 B，完成步數卻一樣。將 xz 直接和 fixed 比較仍有 2 負，不能主張 H 奇偶在各起點都更好。

## 支援範圍與時間尺度

1. [17 份原始輸入的解析結果](sources.json)保留所有宣告的量子位元。9 份納入本輪。3 份 QASMBench 核對完整 Clifford 變換和末端量測，6 份 MiniFlash 原檔沒有量測，直接以 Stim tableau 檢查每條線 X、Z 的像及正負號。沒有補造讀出。
2. 本輪擺放評分器明確拒絕 8 份。3_17_13 含 8 T、6 T†，qec_en_n5 含 1 T，另有 Barenco 和 tof 各 3 份含 CCX。原閘與量測保留，未送入局部評分或裁成子電路。此分母只適用這個評分器，不改既有含 T 支援狀態。9 份均無條件回饋、magic 消耗或條件校正，未測供應政策。
3. [起點及保留格](starts.json)依原生 all_sides 對 4／5／8 位元使用 Compact 5×5、7×5、9×5 或 SquareSparse 7×7、9×9、9×9。每次只在同板形、同資料格、同工廠格內比較，不跨板認列收益。無額外並行上限。
4. [助教模型](../../ta_cost/profile.json)對 H 計零步並交換 X/Z。CX 從控制 Z 到目標 X，中間至少一空格，兩端和完整路徑占兩步。S、S† 占資料與一空 Z 鄰格一步。X、id、初始化、量測和釋放為零步。Rotate 若觸發占相鄰輔助格三步，這 490 次均無 Rotate 或 Move。資料位置固定。核對閘、古典相依、完整生命期、等待、輔助格及工廠保留。沒有加轉彎成本。
5. [SCMR 原生路由](units.json.xz)只比對 CX 序列。TA 步數另取完整事件圖的最晚完成時間。這批沒有產出對應的實體編碼電路，LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns、physical makespan 均為 null。既有 [hs4 受限 backend 驗證](../../docs/NATIVE_FT_TIMELINE_2026-12-02_ZH.md)使用另一套資源，不能移植換算。μ=0，0 new shots，沒有 Monte Carlo、解碼或新 DEM。

## 驗證與複現

從 [30f111c](https://github.com/yoyocar2333/Descot/commit/30f111cc388cf824ecfa7f43b6118589974ec172) 的乾淨樹建立隔離副本。先重讀 12/31 的 2,400 筆封存，再對 18 個原生起點核對未改與關閉回呼的 build_phased_map，移位直接核對 sim_anneal。先驗證起點及退火後的 130 組相異 unit 對照，包含既有更正電路的兩個 schedule hashes。加入新選擇後共 148 組，逐一對照原生與關閉補丁的步序、統計及 RNG。空閒資料格也不能被路徑穿過。

mapper seed 1001，routing seed 1。原生搜尋參數和停止規則見設計。每組輪換五策略執行順序，單程序各跑一次。每策略整體 CPU／wall 上限 10／30 秒，其中路由及時鐘編譯上限 1／5 秒。這是相同的回傳後驗收上限，各策略實耗不同。原生 timeout 300 秒，模型上限 10,000 步。98×5=490 次完整編譯全部通過，拒絕 0，最大實耗 CPU 0.490、wall 0.493 秒以內。未重抽或挑最佳次數。

計時含來源解析、擺放、試走、原生路由及完整事件建立，不含匯入、建板、初始抽格、控制組驗證、讀回及寫檔。逐次 timing 以秒記錄，placement_score_s 包含於 placement_s，另外列 native_routing_exclusive_s、scorer_s、lowering_s、other_s 等。計時為本環境的單次觀測。讀回以相依層重算 B，以 BFS 重查試走端口、路徑及無路情形，以子集遞迴重算最大匹配，核對候選順序、成本、邏輯和時間帳。[程式與依賴雜湊](manifest.json)及摘要中的 raw 雜湊可核對原始資料。

在 repository 根目錄使用 CPython 3.12.16、[固定依賴](../../requirements-lock.txt)和相鄰的乾淨 ../external/wisq。先讀回封存，另跑時給全新目錄。

```bash
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
V=.venv/bin/python
T=results/placement_ties_2026-12-31
N=results/placement_transfer_2027-01-01
"$V" "$T/run_ties.py"
"$V" "$N/run_transfer.py"
"$V" -m pytest -q "$N/test_portability.py"
fresh=$(mktemp -d)
"$V" "$N/run_transfer.py" --run "$fresh/out" "$fresh/wisq"
"$V" "$N/run_transfer.py" --replay "$fresh/out"
```

[本輪新增測試](test_portability.py) 8 項。依[兩組回歸指令](../placement_windows_2026-12-29/README_ZH.md#重現與下一步)，第一組再含本輪、12/31 test_ties.py 及 12/30 test_helper.py。分程序通過 250＋21 項，未跑全庫。

## 事後診斷與下一步

原生擺放大多已達下界，全面試走的成本很高。可先對所有互無先後關係的 CX 建圖。忽略路徑時的最大匹配是任一擺放能達到的上界，因為加入幾何限制只能刪邊。若依原順序首次達到 B=0 且匹配達上界，後面就沒有更優或更早的候選。只在已保存的 18 組 xz 逐項讀回，這個截斷規則的選擇全部相同，需檢查的試走順序從 7,784 降至 3,914。**這是事後計數，沒有量到提前停止的編譯時間。** 下一輪先凍結規則和完整掃描對照，檢查路徑、RNG、選擇與事件一致性，再看算上上界計算後能否真正省 CPU。不調整預設，不動未見家族。

以下接續上面的 V、N，重算下界、原生起點步數和事後試走數。

```bash
"$V" - "$N" <<'PY'
import json, sys
from pathlib import Path
base = Path(sys.argv[1])
sources = json.loads((base/"sources.json").read_text())
rows = json.loads((base/"summary.json").read_text())["report"]["cases"]
cost = dict(cx=2, s=1, sdg=1, x=0, h=0, measure=0, id=0)
for row in rows:
    finish = {}
    for op in sources[row["name"]]["program"]["operations"]:
        ready = max((finish[i] for i in op["predecessors"]), default=0)
        finish[op["id"]] = ready + cost[op["name"]]
    lb = max(finish.values())
    assert all(a["steps"] >= lb for a in row["arms"].values())
    if row["k"] == 0:
        print(row["name"], row["board"], lb, *(row["arms"][a]["steps"] for a in ("sa", "fixed", "xz")))
# Check a possible stopping rule on logs only. No timing or new placement.
import lzma, networkx as nx
full = prefix = count = 0
with lzma.open(base/"trials.jsonl.xz", "rt") as stream:
    for line in stream:
        i, arm, trial = json.loads(line)
        if arm != "xz" or rows[i]["k"] != 0:
            continue
        count += 1
        g = nx.Graph()
        g.add_edges_from(sources[rows[i]["name"]]["program"]["incomparable_cx_pairs"])
        upper = len(nx.max_weight_matching(g, maxcardinality=True))
        p = trial["placement"]["pool"]
        stop = next((j+1 for j,c in enumerate(p)
                     if c["boxes"] == 0 and c["matches"] == upper), len(p))
        chosen = min(range(stop), key=lambda j: (p[j]["boxes"], -p[j]["matches"], j))
        assert trial["placement"]["index"] == chosen
        full += 2 * len(g.edges) * len(p)
        prefix += 2 * len(g.edges) * stop
print(count, full, prefix)
PY
```

[DASCOT v3 §4](https://arxiv.org/pdf/2311.18042v3) 已有交換、端口及路由順序搜尋。[O3LS v1 §III-C](https://arxiv.org/html/2604.15099v1) 有方向與操作時間建模，[Hamada 等 v6 §3.5](https://arxiv.org/html/2401.15829v6) 有前瞻與三維路由。[Litinski v3](https://arxiv.org/html/1808.02892v3) 的 tile 時間有其協議前提。依[既有逐版核對](../../docs/NATIVE_FT_TIMELINE_2026-12-02_ZH.md)，本輪只有固定 wisq 參與實測，其他方法的同來源實作及其相對效能仍未驗證，不主張首創。
