# 完整 Simon 的製備排程實驗

在固定 9×9 版圖上，沿用原生 DASCOT 選出的路徑。當 CNOT 已經開始、下一個 T 或 T† 確定需要 magic state，就讓空閒工廠開始製備。**完整 Simon 從 138 步縮短到 122 步，省 16 步（11.6%）。** 這是助教成本模型下的一個已見開發案例。

| 製備時機 | Time step（助教模型） | Compile time（wall 中位數） |
|---|---:|---:|
| 基準，等前一個 CNOT 完成 | 138 | 31.441 ms |
| 提早製備，與 CNOT 同時開始 | **122** | 29.652 ms |

[程式改動](overlap.py#L45-L55) · [原作者程式與既有接點的差異](../native_reward_cpu_2026-12-13/native.diff) · [六次實測](summary.json) · [實驗前凍結版本](https://github.com/yoyocar2333/Descot/commit/0447ce9c85ec2ace18f8ee3f8f03dc5036131a0b)

![第一個 T† 的 CNOT、製備與運送，完成時間由第 19 步提前到 17 步。](timing.svg)

## 這 16 步從哪裡來

第一個例子在展開後的編號 9、10。CNOT 在 [4,6) 占住兩端和整條路徑。工廠 53 和路徑分離，能把製備從 [6,16) 移到 [4,14)。製備完成才開始運送，依序走 53 → 52 → 61，在資料 patch 60 的 Z 邊執行 T†，於第 17 步完成。基準用同一條路，於第 19 步完成。

全電路有些製備可並行。14 份製備中，一條最長相依路徑經過 8 次觸發。每次少等 2 步，合計省下 16 步。兩組各需 140 個製備 tile-steps，工廠同時製備的尖峰都是 3，預備庫存皆為零。沒有增設工廠或縮短單次操作。

**雙向驗證。** [事後分析](mechanism.py) 依操作、來源、位置、路徑、持續時間與出現次序對齊兩份圖。各有 126 個事件和 638 條限制（含重複資源邊，共用時鐘 Commit 另計）。保留所有來源、運送、供應、釋放、資源占用先後，只交換 18 條製備觸發邊的延遲 2 ↔ 0。一次需求檢查可同時涉及多個前驅，因此觸發邊數與製備份數不同。兩個方向都精確重建對方 126 個開始時間及 122、138 的終點。此檢查只解釋既有排程，排程器看不到另一組的後續事件。沒有證明 122 是全域最短。

## 原生 DASCOT 改在哪裡

1. [wisq 97c12a5 的 sarouting.py](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py) 保留原 mapping、driver、enumeration／SA、criticality 和 Dijkstra。隔離 worktree 套用原有 [trace](../../patches/wisq-native-trace-v1.patch) 與 [TA 時鐘](../../patches/wisq-native-ta-cost-v1.patch) 接點，共新增 32 行。本次沿用這份 diff。先用原版與關閉接點的版本重現 22 個 SCMR slots，路徑、嘗試次數、亂數終態皆相符，schedule SHA-256 為 `0c6237d12d44a35509fe4fab5c2fca8e0f1e26473c113621650f244dbd69a71f`。
2. [編譯入口](experiment.py#L132-L167) 仍呼叫原生 `sim_anneal_route`。兩組都用[既有 TileClock](../../ta_cost/model.py#L184-L205) 管理冷啟動的 16 個工廠位置。基準完全重現[無額外資源上限的 138 步事件紀錄](../ta_ccx_2026-12-13/timeline.json)，逐 byte 相符。
3. 這次新增 [SupplyClock.launch](overlap.py#L45-L55)。先讓父類別鎖定已選路徑，然後才檢查有唯一直接 CX 前驅且無條件的 T／T†。統計前驅已啟動、尚未服務的需求，扣除製備中和已備妥庫存，沿用原規則按距離和位置編號選空工廠。只允許製備先行，閘的相依與供應就緒檢查照舊。遇到其他 T 依賴型態直接拒絕。這是新的供應政策，對照組和實驗組都保留原生評分。

## 實驗範圍與可核對的數字

- [完整 QASMBench Simon n6](../../benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm) 固定來源 revision `357b942396d5c2b7cbc1c229c585a6ef5ccaebac`。原始 24 項含兩個 CCX，依 [Qiskit 2.5.2 標準分解](../ta_ccx_2026-12-13/lowering.py) 保留宏相依，得到 56 項（14 CX、8 T、6 T†、10 H、6 X、6 barrier、6 量測）。保留 q5 及所有輸出位置。本來源沒有條件回授。
- [凍結契約](protocol.json) 固定來源和程式 SHA-256、兩份 profile、[mapping 與版圖](../native_reward_cpu_2026-12-13/protocol.json)、seed 1、每次 1 CPU 秒接受上限、原生 300 秒 timeout、時鐘上限 10,000 步。每次都有最後 CPU 檢查，超額或不完整即停止。依 AB、BA、AB 串行暖跑，沒有補跑或換 seed。6 次都完成。以完整電路步數判定，提前製備 **1 勝、0 平、0 負**。三次重複只用於檢查穩定度和計時。
- 兩組的 24 個啟動前沿、44 次試排的有序候選與選定路徑均相同，plan SHA-256 為 `f401d9b99efec61c72aa8a1e6b0502148d4d7816d635c8467ad96c645b8e7e81`。實際時間和工廠狀態不同。路徑函式呼叫 252 → 224，其中時鐘可行性查詢 168 → 140，餘下均 84 次。保留全部合法並行機會。CNOT／magic 各路徑含端點的方向改變總數均為 42／32，本例不提供 L-turn 額外訊號，無轉彎懲罰。
- [助教時間表](../../ta_cost/profile.json) 的 CNOT 2 步、製備連占 10 步、每相鄰 Move 1 步、Z 邊 T 或 T† 1 步。H 為 0 步並交換 X/Z 邊。Commit 推進共用時鐘，量測與釋放保留於事件圖。兩組都做了 44 個 magic Move，資料 Move 與 Rotate 均 0。重播完整通道和每段中間占用，每一份製備都只消耗一次。製備完成到取走的庫存等待皆為 0。
- 資料存活量 828 → 732 patch-steps，保護等待 714 → 618。依各時刻 6 個資料位置、16 個專用工廠位置及全部預約格的聯集累加，3408 → 3056 tile-steps。單計預約總量均為 640 tile-steps。
- [完整驗證](check.py) 每次重播 32 個前沿內去重的候選，檢查排程、占用與供應紀錄。任意輸入 64×64 邏輯算符最大誤差 2.50×10⁻¹⁶，64 個聯合讀出 POVM effects 最大誤差 1.25×10⁻¹⁶。這是理想邏輯語意驗證。

### 時間分帳

| 政策 | SCMR 投影 slots | TA 步 | LS τ | 來源 H 次數 | H layers | template blocks-z | QEC rounds | Stim TICK | ns | 編譯 wall s 中位數 |
|---|---:|---:|---|---:|---|---|---|---|---|---:|
| 按需 | 22 | 138 | null | 10 | null | null | null | null | null | 0.031440850 |
| 提早 | 22 | 122 | null | 10 | null | null | null | null | null | 0.029651749 |

SCMR 只投影路由閘，TA 從完整事件相依計時，兩者無固定換算。各階段 wall 中位數如下，單位 ms。前端包含檔案讀取及 CCX 展開，時鐘 lowering 包含可行性查詢。driver 包含 routing、scorer、時鐘及候選記錄，避免重複加總。各欄分別取中位數。

| 政策 | 前端 | routing 淨額 | scorer | 時鐘 lowering | 候選記錄 | driver 含子項 | 其他建置及紀錄 | 整體 CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 按需 | 7.632 | 6.374 | 0.0155 | 12.052 | 4.932 | 23.475 | 0.425 | 30.675 |
| 提早 | 5.883 | 6.039 | 0.0165 | 11.138 | 5.334 | 22.539 | 0.370 | 27.993 |

匯入、環境準備、舊 mapping 產生、原生控制、寫檔及驗證在計時外。兩組 CPU 上限相同，實耗不同。wall 的三次原值分別為 40.921／31.441／29.220 和 26.825／29.969／29.652 ms，樣本不足以主張編譯加速。校準、physical compile、Monte Carlo、decode 均未執行，時間為 null。

## 證據與重現

[凍結雜湊](freeze.sha256) · [逐次執行紀錄](journal.jsonl) · [路徑、候選、計時、資源與事件](raw.json.gz) · [完整圖與邏輯證書](proof.json.gz) · [檔案 SHA-256](SNAPSHOT.sha256)

在此批結果 commit 的乾淨 checkout 根目錄執行。使用 Linux、CPython 3.12.16、[固定依賴](../../requirements-lock.txt)，含 TQEC `50fa2210597632a79bd266b56a5fb8d9b00747bb`。第一次安裝時，在空的相鄰目錄準備 wisq。若已有工作副本，先確認版本及乾淨程度，保留原修改。

```bash
uv venv --python 3.12.16 .venv
uv pip install --no-deps -r requirements-lock.txt
git clone https://github.com/qqq-wisc/wisq.git ../external/wisq
git -C ../external/wisq switch --detach 97c12a5e22cf16e37288c60a0a5735c58c6fe8ca
```

日常只需讀檔核對。第一個測試組含 13 項新契約測試，連同既有相關組共 45 項通過。本批沒有重跑全庫測試。

```bash
D=results/native_supply_overlap_2026-12-14
(cd "$D" && sha256sum --check SNAPSHOT.sha256)
.venv/bin/python "$D/check.py"
.venv/bin/python "$D/mechanism.py"
.venv/bin/python -m pytest -q "$D/test_overlap.py" tests/test_native_cpu_reward.py tests/test_ta_cost.py tests/test_ccx_source.py
```

獨立複現才執行下列命令。會在 `../external/wisq-supply-20261214` 建立或核對隔離副本，輸出寫到新目錄。保留原記錄，事後圖解與雙向驗證不參與編譯選擇。

```bash
OUT=$(mktemp -d)
.venv/bin/python "$D/experiment.py" prepare --out "$OUT"
.venv/bin/python "$D/experiment.py" run --out "$OUT"
.venv/bin/python "$D/check.py" --out "$OUT" --publish
```

## 與文獻及原結果的關係

| 原文版本 | 對本實驗的意義 |
|---|---|
| [DASCOT v3，2025-04-28](https://arxiv.org/abs/2311.18042v3)，第 6 頁 | 原 SCMR 採指定 magic-state 位置及充足供應假設。138 是本組把原生策略接上冷啟動 TA 模型的基準，不能當作論文報告的執行時間。 |
| [Litinski v3，2019-02-03](https://arxiv.org/abs/1808.02892v3) | 資料區、蒸餾區與吞吐量的時空取捨已有先例。此處 10 步源自助教表，未移植特定蒸餾電路。 |
| [O3LS v1，2026-04-16](https://arxiv.org/abs/2604.15099v1) | 版圖搜尋與寬鬆排程也處理空間與平行度。本例鎖定版圖，沒有重建其 15-to-1 實驗。 |
| [Hamada 等 v6，2026-04-06](https://arxiv.org/abs/2401.15829v6) | 三維路徑方向與轉折限制已有研究。二維路徑改向不能直接計為資料 patch 的旋轉。 |
| [PureMagic v6，2026-07-27](https://arxiv.org/abs/2512.06484v6) | 供應與排程協同已有先例，該文處理隨機 magic-state cultivation。本實驗以確定的前驅及固定製備時間測試一項觸發規則。 |

本次執行的原始 artifact 是固定版 wisq。其餘為原文方法對照，未驗證各 artifact 是否有完全相同的觸發條件，也沒有同預算跨工具排名或首創判定。One48、Two48 與 Author+Two 的既有定位和停止結論保持不變。

## 採納範圍

保留為開發候選。要採用這個排程，需要工廠確實能在不共用 CNOT 占用格的情形下同步開始製備。本模型假定 T／T† 校正可立即追蹤，沒有物理注入、校正延遲或編碼電路證明。**0 new shots，μ = 0**，不推論解碼錯誤率。兩次 unit 控制及六次 TA 編譯，無新 mapping 或 physical compile。

[既有來源分母](../ta_ccx_2026-12-13/support.json) 維持完整 TA 3/7，原 physical 3/10，終端 Pauli 回授另列 1/10。本次只納入一個已見 Simon，未見家族保持封存。下一步先以固定的其他完整開發來源檢查直接前驅條件與工廠衝突，逐一保留拒絕原因。再對符合條件的來源凍結相同資源與 CPU 上限、原方法對照及無額外上限基準。若增加等待或改變可行候選，照錄完整勝平負。實體供應與校正時間驗證通過後才能討論容錯執行時間。
