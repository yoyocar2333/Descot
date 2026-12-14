# 工廠提早開工，何時能讓更多 T 閘並行？

在原作者附的完整 `3_17_13`，相同 11×11 版圖和原生 criticality 搜尋下，**提早製備讓執行時間從 120 降到 115 步，縮短 4.17%**。在唯一 T 閘接於 H 之後的 `qec_en_n5`，兩種模式都用 33 步。這是助教成本模型下的兩份開發資料。

| 完整電路與製備時機 | Time step（TA） | Compile time（wall 中位數） |
|---|---:|---:|
| 3_17_13，按需 | 120 | 38.212 ms |
| 3_17_13，允許提早 | **115** | 37.689 ms |
| qec_en_n5，按需 | 33 | 9.859 ms |
| qec_en_n5，允許提早 | 33 | 9.540 ms |

[新程式](mixed.py#L33-L61) · [原生接點 diff](../native_reward_cpu_2026-12-13/native.diff) · [事前凍結](https://github.com/yoyocar2333/Descot/commit/947e1623b189ae7fc530110a5db37352c59f554f) · [12 次實測與摘要](summary.json) · [原始路徑與時間軸](raw.json.gz)

![完整 3_17_13 在第 12 步多啟動兩條運送，但工廠 1 後來受通道阻擋而等待 9 步。](timing.svg)

## 從同一次選擇看到收益與代價

**第一段，供應改變可行的並行數。** 以展開後、從 0 開始的 source ID 表示。第 2 步，H #3 已完成且 CNOT #2 啟動。兩組均為 H 後的需求啟動工廠 3。提早模式同時看見 CNOT 後的兩個需求，扣除已有的一份，另啟動工廠 77、115。基準等第 4 步 CNOT 完成才補足。兩組都從空庫存開始，每份都須製備整整 10 步。庫存由所有需求共用，沒有指定某份一定交給某個 T。

第 12 步兩組各試了相同順序的 7 次排列（含重複），#4、#5、#6 都能各自先走。基準只有工廠 3 備妥，7 次都只能啟動 1 條運送。提早模式有 3 份庫存，7 次都能啟動 3 條互不衝突的運送。#4、#5 由第 23 步提早到第 15 步完成，下一個 CNOT #7 可以先開始，無須等 #6 結束。原生 criticality 與路徑演算法相同，供應時點也影響選到哪座工廠，後續可行候選和幾何會改變。

**第二段，製備完成仍要等路。** 第 59 步，供應已就緒，#22 的資料 Z 端口為 93、95。工廠 1 的水平出口只有 0 和 2，格 0 旁的格 11 為其他專用工廠，格 2 則由 #21 的通道保留到第 68 步。依同一個完整通道預約規則，連續 9 步都無法從工廠 1 通往資料。#22 在第 68 步開始運送，第 81 步才完成，比基準第 80 步晚 1 步。最終結果取兩份完整事件圖，各段局部差值不能直接相加減。

[連通性檢查](connectivity.py) 在每個時刻用已保留的來源前驅、H 交換後的端口、存活資料、工廠和通道占用重建空格連通區。逐一核對兩組所有就緒閘是否可行，連等待中的空前沿也納入。去除重複計時後，171＋158＋21＋21 個判斷全部符合實際查詢。這是對已存軌跡的獨立檢查，沒有尋找更短替代路線。[逐步證據](connectivity.json.gz)

## 程式差異與比較方式

- [原版 wisq](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py) 固定 `97c12a5`。乾淨副本另開 worktree，既有 trace 和 TA 接點共加 32 行，diff 與前批完全一致。原版及關閉接點模式共 4 次 unit 控制，全部重現舊 schedule hash、路徑、搜尋次數、RNG 終態。保留作者 mapping、driver、enumeration／SA、criticality、Dijkstra 和所有合法並行候選。[實際呼叫](mixed.py#L135-L162)
- [12/14 的 SupplyClock](../native_supply_overlap_2026-12-14/overlap.py) 要求每個 T／T† 都有唯一直接 CX 前驅，這兩份來源均遭舊入口拒絕。本次 `MixedClock` 只擴充准入與前驅索引。保留原本的 request、launch、record。**僅已選定的 CNOT 啟動會觸發提前檢查**。H 在此模型耗時 0 且交換 X／Z 邊，只在完成後計入未服務需求。供應量含準備中和已完成的庫存。T 閘及運送仍須等前驅完成且庫存已備妥。條件式、缺少前驅、多前驅及其他未驗證型態明確拒絕。
- [原作者 3_17_13](../../benchmarks/original_route_2026-11-30/3_17_13.qasm) 與上述 wisq revision 逐 byte 相符，完整 36 項包含 17 CX、8 T、6 T†、4 H、1 X。14 個 T 類需求有 11 個 CX 前驅和 3 個 H 前驅。16 個 data patch、20 個冷啟動工廠，無額外硬體限制。原始語意為酉運算，沒有量測。保留 13 條旁觀線的全程存活與等待，驗證完整作用為活躍 3 線的算符張量 13 線恆等，最大誤差 1.78×10⁻¹⁵。
- [QASMBench qec_en_n5](../../benchmarks/public_2026-11-02/qasmbench/qec_en_n5.qasm) 固定 [357b942](../../benchmarks/public_2026-11-02/manifest.json)，9×9 版圖、5 個資料位置、16 座工廠。保留 30 項、5 個輸出及原始目的位元。唯一 T 的前驅為 H。除模式標記外，兩組事件、庫存與候選完全一致。32×32 算符及 32 個聯合讀出 POVM effects 最大誤差分別為 2.78×10⁻¹⁷、6.04×10⁻¹⁷。
- 按需模式沿用[原 TA profile](../../ta_cost/profile.json)。兩份完整時間軸均逐 byte 重現歷史無額外上限基準（[120](../native_time_pool_2026-12-10/native/timeline.json)、[33](../ta_cost_2026-12-09/timeline.json)）。同一來源兩模式固定 seed 1、同一份 mapping、原搜尋參數及每次 1 CPU 秒接受上限。原生 wall timeout 300 秒、模型上限 10,000 步。每次最終再檢查 CPU，禁止逾時接受部分結果或更換 seed。依 AB、BA、AB 串行暖跑，12 次均完成，最高 CPU 實耗 82.031 ms，上限未觸發。共同上限不保證 CPU 實耗相等。
- **按來源計 1 勝、1 平、0 負。** 其中一份為無觸發的負控制。歷史 Simon 兩模式與無 T 的 S† 來源兩版圖只重播已選動作，保留 138／122、96／96，不加入勝平負。[原 QASMBench 分母](../ta_ccx_2026-12-13/support.json) 維持 TA 3/7、其他 4 份待驗證，原 physical 3/10、終端 Pauli 回授 1/10 分列。原作者電路另列。未動用未見家族，也未重啟舊 selector。

### 完整時間、資源與計時

| 來源與模式 | SCMR slots | TA 步 | LS τ | 來源 H 次數 | H layers | blocks-z | QEC rounds | Stim TICK | ns | compile wall s 中位數 |
|---|---:|---:|---|---:|---|---|---|---|---|---:|
| 3_17_13 按需 | 21 | 120 | null | 4 | null | null | null | null | null | 0.038212404 |
| 3_17_13 提早 | 21 | 115 | null | 4 | null | null | null | null | null | 0.037689450 |
| qec_en 按需 | 11 | 33 | null | 14 | null | null | null | null | null | 0.009859038 |
| qec_en 提早 | 11 | 33 | null | 14 | null | null | null | null | null | 0.009539515 |

SCMR slots 取獨立 unit 控制，TA 時鐘從完整事件與資源相依計算。兩者無固定倍數。CNOT 2 步、每相鄰 Move 1 步、T／T† 1 步、Rotate 3 步、量測與釋放 0 步。這批沒有資料 patch 移動或旋轉。第 59 步的阻塞依完整通道保留至注入結束的模型成立。T 校正採即時追蹤。對實體編碼、通道能否提早釋放與校正延遲仍須另驗。

| 3_17_13 | 按需 | 提早 |
|---|---:|---:|
| 製備份數／製備 tile-steps／同時製備尖峰 | 14／140／3 | 14／140／3 |
| 有獨立首選證據的庫存不足前沿／全部啟動前沿 | 4／27 | 3／25 |
| 備妥後累計等待／magic Move | 0／72 | 9／62 |
| 資料 patch-steps／保護等待 | 1920／1766 | 1840／1696 |
| 固定資料、工廠與預約聯集／預約總 tile-steps | 5154／1142 | 4908／1066 |
| CX／magic 含端點轉彎總數 | 55／36 | 57／32 |
| 試排次數／路徑呼叫（含模型查詢） | 51／268 | 46／246 |
| 事件圖節點／限制邊，含同資源的重複限制 | 154／937 | 144／921 |

兩組完整路徑與全域候選池不同。上表的不足前沿須有多個不同 T 實際先試成功且數量超過可用庫存。前沿總數也不同，不能以次數差直接解釋整體收益。彎數只記方向變化，本次未加入懲罰。另在各次實際試過的池內以 gate count 重排，各有 1 個前沿與原 R1 首選不同，qec_en 皆為 0。這只檢驗同池首選，沒有執行另一條 gate-count 完整排程。

| 各階段中位數（ms） | 前端 | routing 淨額 | scorer | 時鐘 lowering 含查詢 | 候選記錄 | 整體 CPU |
|---|---:|---:|---:|---:|---:|---:|
| 3_17_13 按需 | 3.602 | 10.315 | 0.021 | 15.615 | 7.889 | 36.973 |
| 3_17_13 提早 | 4.240 | 9.633 | 0.021 | 15.349 | 7.709 | 35.366 |
| qec_en 按需 | 3.205 | 1.411 | 0 | 2.383 | 2.599 | 8.331 |
| qec_en 提早 | 2.480 | 1.095 | 0 | 2.238 | 2.808 | 8.265 |

前五欄為 wall，各取中位數。編譯另含建置與 ledger，排除匯入、已存 mapping 生成、unit 控制、驗證與寫檔。qec_en 每次只有單一選擇，原生 scorer 未被呼叫。3_17_13 提早組的三次 wall 為 37.569、37.689、83.900 ms，全部保留，無編譯加速推論。校準、physical compile、Monte Carlo、decode 和對應的實體雜湊為 null。**0 new shots，μ = 0**。沒有解碼錯誤率結論。

## 重現與檔案

[凍結設定與 67 個輸入雜湊](protocol.json) · [執行順序及各次雜湊](journal.jsonl) · [事件圖、庫存與語意證書](proof.json.gz) · [交付清單](SNAPSHOT.sha256)

在此批成果 commit，按[環境設定](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)建立 Linux CPython 3.12.16、[固定依賴](../../requirements-lock.txt) 和相鄰的乾淨 `../external/wisq`。本次沿用已核對的環境，TQEC revision 為 `50fa2210597632a79bd266b56a5fb8d9b00747bb`。從 repository 根目錄執行只讀驗證。

```bash
D=results/native_mixed_supply_2026-12-15
(cd "$D" && sha256sum --check SNAPSHOT.sha256)
.venv/bin/python "$D/reader.py"
.venv/bin/python "$D/connectivity.py"
.venv/bin/python -m pytest -q "$D/test_mixed.py" "$D/test_records.py" \
  results/native_supply_overlap_2026-12-14/test_overlap.py \
  tests/test_native_cpu_reward.py tests/test_ta_cost.py tests/test_ccx_source.py
```

**重播請用 [reader.py](reader.py)**。首次執行凍結的 [validate.py](validate.py) 時，舊檢查器把 JSON 前沿的鍵以字串排序，導致 16 線的索引 10 排在 2 前面，事件相等但最後的 `full replay` 雜湊檢查失敗。按需首筆得到 `295593ac…`，原始檔與事前基準皆為 `d4611118…`。修復只在獨立讀取器的序列化邊界還原數字鍵，逐次比對原紀錄、執行日誌及基準 bytes，保留所有舊檢查和凍結程式。[回歸測試](test_records.py) 同時重現舊失敗和正確讀法。未修改編譯器、評分或 raw，未重跑取結果。格網驗證和圖皆屬事後分析。

共 67 項相關測試通過，未跑全庫。12 次編譯各做獨立重播，合計 297 個前沿內去重候選。圖的每個起點及終點都由相依、供應和預約先後重建，不用實測開始時間固定答案。若要另外複現計時，使用下列新目錄，勿覆寫原檔。隔離副本位於 `../external/wisq-mixed-supply-20261215`。

```bash
OUT=$(mktemp -d)
.venv/bin/python "$D/mixed.py" prepare --out "$OUT"
.venv/bin/python "$D/mixed.py" run --out "$OUT"
.venv/bin/python "$D/reader.py" --out "$OUT" --publish
.venv/bin/python "$D/connectivity.py" --out "$OUT" --publish
```

## 文獻與採納判定

- [DASCOT，2311.18042v3，2025-04-28](https://arxiv.org/pdf/2311.18042v3) 第 6 頁假設從獨立區域以足夠速率供應 magic states。本文 120 步為原生策略接入本組冷啟動 TA 模型的結果，不能與原文的 SCMR 深度直接比較。
- [Litinski，1808.02892v3，2019-02-03](https://arxiv.org/pdf/1808.02892v3) 的資料區與蒸餾區吞吐量取捨，以及 [O3LS，2604.15099v1，2026-04-16](https://arxiv.org/html/2604.15099v1) 的版圖和寬鬆排程，皆涉及並行度、時間與空間。本次固定版圖與助教表的 10 步製備假設。
- [Hamada 等，2401.15829v6，2026-04-06](https://arxiv.org/pdf/2401.15829v6) 的三維路徑轉折與方向，和 [PureMagic，2512.06484v6，2026-07-27](https://arxiv.org/pdf/2512.06484v6) 的動態 magic-state 排程都是相關先例。這次追蹤的是固定工廠、確定需求與真實通道占用。只執行上述 wisq artifact，其他工具尚未做相同預算實測，完全相同的啟動條件有無先例仍未確認。保留既有 Author+Two、One48、Two48 定位，不主張首創。

**保留逐閘啟動為開發候選。** 下一項可檢驗的假說是，配置新增需求時能否從已確定的占用紀錄辨識製備完成時兩個出口都無路可走的工廠。只准使用決策當下已知的資訊。本例工廠 1 於第 49 步開始製備，但 #21 路徑第 57 步才決定，直接讀取那條未來路徑會洩漏資訊。先驗證事前可知性，沒有訊號就停止，不為此例更換 seed、縮減工廠或排除合法候選。實體供應與校正時間、原方法公平比較和未見家族仍待驗證。
