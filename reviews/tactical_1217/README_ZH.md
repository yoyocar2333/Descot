# 12/17 同學提案審查與可執行的幾何預檢

**採用相對幾何與完整占格檢查，保留左右欄讀出的 CNOT 候選。暫不改主線成本或排程器。** 審查對象為 [26dd2f3 的 1217/](https://github.com/yoyocar2333/Descot/tree/26dd2f39c9e13a8b2d2f1fcd938171402d5c3908/1217)，共 10 份 PDF、4 個 HTML、7 份 Python、2 份 Markdown、2 份 JSON。全部 SHA-256 見 [summary.json](summary.json)。本頁留作研究交接。優先工作仍為[含 T 完整來源與回授時鐘](../../results/adder_correction_2026-12-17/README_ZH.md)。

## 先看對完整加法器有多少機會

[預檢](tactical_audit.py#L211-L252)讀取既有 24 組完整排程，逐一檢查 4,680 個已啟動 CX。每組仍是同一來源的 195 個 CX。以下計數在兩種供應與三種回授延遲下均相同。每次只換一個 CX 的幾何，保留其他同時啟動的路徑、既有占用、所有存活資料及工廠位置。

| 每組 195 個 CX | 標準 2×2 空間可放 | 其中方向已合 | 另外可放直線延伸 | 其中方向已合 |
|---|---:|---:|---:|---:|
| 原生，統一 | 0 | 0 | 6 | 2 |
| 原生，交錯 | 0 | 0 | 6 | 4 |
| 6×5，統一 | 10 | 1 | 0 | 0 |
| 6×5，交錯 | 10 | 2 | 0 | 0 |

這是已選啟動時點的幾何篩選，允許旋轉和鏡像作為待驗模板。沒有執行新路由，不能推論其他時點、其他 placement 均無解。方向相合尚需逐方向與格點奇偶驗證，尤其延伸與鏡像不能直接沿用原碼距。單一 CX 即使能縮短，也可能不在關鍵路徑上。若只為一個原可兩步完成的 CX 串接兩步旋轉及一步 CX，合計三步，需要旋轉能與其他操作重疊或後續重用才值得搜尋。

## 四項實測

**1. 重現排程，找出漏鎖。** [原排程器](../../1217/tactical_phase1_2026-12-16/tactical_scheduler.py#L204-L283)判斷 2×2 後只回傳布林值，動作仍保存 BFS 路徑。以圖 13b 相同相對位置，用 (x,y) 表示控制 (2,0)、目標 (0,2)，實際鎖 (2,1)、(2,2)、(1,2)，漏了 (1,1)。此外快版成立時會取代原兩步選項。新 [geometry.py](geometry.py) 以兩端差向量建立局部軸，攜帶四格、八個半邊構成的六段交替邊界、直線延伸及端點，採半開區間整組預約。預覽允許一次方向交換後再接 CX，單側與雙側助手分開檢查。呼叫者要提供合法的成長方向和同單位起訖時間。這是隔離的空間檢查，不自動選擇時間、工法或碼距。

在暫存目錄重跑 [matrix](../../1217/tactical_phase1_2026-12-16/run_phase1_matrix.py)，除以 perf_counter 記錄的時間欄，183/183 筆相符，147 PASS、36 FAIL_TIMEOUT。Simon 的 Mode2、開兩種快速操作且不開 FreeMove，15/15 達到 80 步停止上限。其 [36 項手寫序列](../../1217/tactical_phase1_2026-12-16/run_phase1_matrix.py#L58-L84) 相較[主線 56 項](../../results/ta_ccx_2026-12-13/lowered.qasm)少了 14 個 T／T† 和 6 個 barrier，沒有原量測古典目的地欄位。排程器會把 T、T†、S、S† 當零步。這些資料只用來檢查程式，不列入完整來源勝平負。

**2. 旋轉有可用的邏輯訊號。** [旋轉程式第 311 行](../../1217/tactical_phase1_2026-12-16/verify_primitives_stim.py#L311) 加總 s[3] 的角點列座標，輪數為 s[5]。[重建](tactical_audit.py#L58-L112)在生成 DEM 前停止，逐層數 DEPOLARIZE1 並交叉檢查階段長度。移除資料初始重置與末端讀出後，四個實例的無雜訊 X、Z 邏輯傳播皆可解出量測紀錄。尚未驗證實體 syndrome extraction 的完整閘時序。

| 距離與操作 | JSON 原值 | 實際 MPP 層含首尾 | 扣除首尾各兩層 | 最大活躍 data 數 |
|---|---:|---:|---:|---:|
| 3 Sequential | 8 | 12 | 8 | 15 |
| 3 Balanced | 4 | 10 | 6 | 21 |
| 5 Sequential | 22 | 16 | 12 | 45 |
| 5 Balanced | 12 | 12 | 8 | 45 |

[旋轉動畫](../../1217/viz_rotate_2tick.html#L80-L86) 的 d=3 Balanced 顯示 15，實際 21。Orozco-Ruiz 與 Crawford [2612.18734v1，Table I、§IV](../../1217/pdfs/ROTATE_2_tick.pdf) 的 Sequential 為 2d+2 輪、Balanced 為 d+3 輪，d=3 特例與 Extended 重合，表中排除首尾。單側和雙側空間不能互換。另一本 [KOVAL-Q 2604.12560v1，Fig.12–13](../../1217/pdfs/SAT_automation.pdf) 的兩 beat 旋轉需要 2×2 區域，該文定義每 beat 為 d cycles。三種工法分開建模。上述輪數不能直接替換助教表的 time step。

**3. 兩個 CNOT 檢查實際用了不同讀出。** 對照 [KOVAL-Q 圖示](../../1217/cnot2x2.html)、[讀出電路](../../1217/tactical_phase1_2026-12-16/verify_kovalq_2d_stim.py#L372-L436) 與 [Bell 檢查](../../1217/tactical_phase1_2026-12-16/verify_kovalq_2d_stim.py#L576-L616)。以 Fig.13b 的 Q3 為控制、Q0 為目標。移除固定輸入和末端量測，保留前、中、後各三輪。以 Stim solve_flow_measurements 求解量測補償，has_flow 覆核帶符號結果。下表是同一 d=3 幾何，僅對照指定改動。

| [開放輸入輸出檢查](tactical_audit.py#L115-L189) | Xc → XcXt | Zc → Zc | Xt → Xt | Zt → ZcZt | Stim TICK |
|---|---|---|---|---|---:|
| 上排 Z、下排 X，原 LER 建構器 | 缺失 | 通過 | 通過 | 通過 | 101 |
| 左欄 Z、右欄 X，與 Bell 檢查同方向 | 通過 | 通過 | 通過 | 通過 | 101 |
| 左右欄，再拆開重用操作數的 CX 層 | 通過 | 通過 | 通過 | 通過 | 128 |

原電路只宣告控制端單一 Z observable。上排／下排版本缺 Xc 傳播，所以不能把該 LER 套到左右欄。12 個 CX 指令群內同一 qubit 被重用。Stim 可依序執行，但這些群不能當全並行的雙位元閘層。示範修補保留順序，遇到重用即分層。128 是這種保守切法的 TICK 數，含準備與收尾，沒有當成最短時間。修補後須重建 detectors、回授與噪聲，尚無 d=5 或 LER 不增加的結論。原旋轉比較亦使用不同噪聲位置的記憶與 MPP 電路，不能以少量或零失敗判定不劣。

**4. CircLS 後端能建構，但操作不同。** 原目錄未附腳本預期的 CircLS-main。另固定 [CircLS 1501f63](https://github.com/John-YuehanZhang/CircLS/tree/1501f632f28e54188e57042abeaf450c3a300870)，同學當時使用的版本未確認。[五個案例](../../1217/tactical_phase1_2026-12-16/run_circls_lturn_verified.py) 逐一以 seam=True 建構，qubits 為 65、65、63、200、88，observables 為 1、1、1、2、2，與紀錄相符。操作是四個 M_ZZ 和一個 M_ZZZ，第四例只有一片 OBS1 障礙。未重跑錯誤搜尋或取樣。原腳本使用有截斷的 search_for_undetectable_logical_errors，不等於窮舉證書。依 [CircLS 2608.23819v2 §5.1–5.2](../../1217/pdfs/CircLS_%20Compiling%20Lattice%20Surgery%20to%20Physical%20Circuits%20with%20Dynamic%20Allocation.pdf)、[轉角圖](../../1217/circls_lturn_rules.html) 與[實作](https://github.com/John-YuehanZhang/CircLS/blob/1501f632f28e54188e57042abeaf450c3a300870/circls/core/multi_patch_coupler.py#L1373-L1394)，2d+2 是粗格原點間距，接縫額外一排或一欄 data。切角與補 weight-3 隨間距分情況。不能把這些局部規則無條件貼到 [221 延伸](../../1217/221.html) 或 Bell-CNOT。

## 接入順序與停止條件

| 位置 | 具體修改與通過條件 |
|---|---|
| [geometry.py](geometry.py) | 已可篩相對位置、軸、四格、直線延伸、半開租約及旋轉後接 CX。保留原 CX，未認證模板只作診斷。 |
| [ta_cost/model.py](../../ta_cost/model.py) 的 pairs、launch、reserve 與 [profile](../../ta_cost/profile.json) | 待獨立 opt-in profile 分離 KOVAL-Q、gradual 與 CircLS。要有中間足跡、時鐘換算、回授及逐方向資格才能允許快版。 |
| [原生接點](../../patches/wisq-native-ta-cost-v1.patch)與 [forecast](../../results/native_ready_group_2026-12-12/run.py#L86) | 保留原生搜尋，候選需綁定實際形狀和共同資源。沿用狀態複製方法，不重啟已停止的局部評分。 |
| [author_two_step.py](../../author_two_step.py#L19-L60) | 舊版只用 gate ID 快取，預設下一前沿已釋放路徑。另建 opt-in 兩步試算，含時間、方向、位置、占格、庫存、回授，先驗同池及 CPU 開銷。 |
| [完整時鐘與驗證](../../results/adder_correction_2026-12-17/verify_correction.py) | 保留全部來源和量測、T 供應／條件校正。待完整組合、兩碼距、同噪聲解碼與預先定義不劣界通過才評估正式取代。 |

本輪 0 new shots，μ=0，沒有新增 DEM、noisy pilot、主線比較或可宣稱的 makespan 收益。沒有改同學檔案、預設成本、舊成績或簡報。

## 重播

使用主線固定的 Linux Python 3.12.16、Stim 1.16.0、PyMatching 2.4.0。下列 clone 僅在相鄰目錄尚無此獨立 checkout 時執行。只建構 CircLS 案例，沒有安裝覆蓋主線環境。46 項相關測試通過。

```bash
git clone https://github.com/John-YuehanZhang/CircLS.git ../external/circls-1217
git -C ../external/circls-1217 switch --detach 1501f632f28e54188e57042abeaf450c3a300870
D=reviews/tactical_1217
.venv/bin/python "$D/tactical_audit.py" --verify
.venv/bin/python -m pytest -q "$D/test_tactical_audit.py" results/adder_correction_2026-12-17/test_correction.py tests/test_ta_cost.py
```
