# 支付 T 閘校正後，提前製備在另外兩份完整電路仍可縮時

**Simon 少 16 步，原作者 3_17_13 少 12 步，QEC 編碼器持平。** 主比較固定每份來源的原生版圖、工廠埠、初始朝向與搜尋參數。沿用[加法器的 Joint 回授模型](../adder_correction_2026-12-17/README_ZH.md)，只改工廠何時能開始製備。這是三份已見開發來源的模型結果。加法器不重複計入。

[事前凍結 2a6343e](https://github.com/yoyocar2333/Descot/commit/2a6343ede2e9d0b4d3c85d66cd6ab4a7b3d6f48b) · [設定與雜湊](freeze.json) · [原生接點 diff](../native_reward_cpu_2026-12-13/native.diff) · [編譯](transfer.py) · [全部結果](summary.json) · [原始資料](raw.jsonl.xz) · [重播](verify_transfer.py)

## 比較結果

箭頭左側在 T／T† 就緒時接單，右側允許在唯一直接 CX 前驅啟動時接單。H 前驅必須完成。工廠不預存魔術態。兩組的資料閘都要等前驅完成、供應就緒、有合法通道才能啟動。主比較控制器額外等待 δ = 0，仍須保留條件校正時窗。

| 完整來源 | Time step（Joint） | Compile time（毫秒，三次中位數） |
|---|---:|---:|
| [Simon n6](../../benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm) | 124 → **108**（−12.90%） | 27.789 → 26.690 |
| [3_17_13](../../benchmarks/original_route_2026-11-30/3_17_13.qasm) | 102 → **90**（−11.76%） | 30.547 → 29.554 |
| [qec_en_n5](../../benchmarks/public_2026-11-02/qasmbench/qec_en_n5.qasm) | 32 → 32 | 6.714 → 6.666 |

三份各算一次，**2 勝、1 平、0 負、0 未完成**。每組三次的路徑、候選與事件雜湊一致。額外等待 1、2 步各做一次配對，不加入主比較。Simon 依序 132 → 116、140 → 124，3_17_13 為 108 → 96、114 → 102，編碼器為 33 → 33、34 → 34。這只測固定延遲，未模擬回授排隊。編譯時間有波動，Simon 提早組有一次 56.828 ms，完整保留，尚不足以判定編譯加速。

## 為什麼省，代價在哪裡

**Simon 的 44 次候選試算與全部選中路徑逐項相同。** 以下為首個 T†，ID 從展開後的 0 起算，區間左閉右開。

| 動作 | 按需 | 提早 |
|---|---:|---:|
| CX #9 | [4,6) | [4,6) |
| 工廠 53 製備 | [6,16) | [4,14) |
| T† #10 聯合 ZZ 與末端 X 讀出 | [16,17) | [14,15) |
| 條件 S† 或等長保留，結尾依 X 結果修正 Z | [17,18) | [15,16) |
| 後繼 CX #11 | [18,20) | [16,18) |

整張事件圖中，一條最長鏈有 8 段製備，共 80 步，外加 8 步聯合量測及 8 步校正。與製備重疊後，CX 在這條鏈上貢獻的時間由 28 降為 12。全部 14 個 CX 都做完，14 份魔術態都付費。不能把每份提早兩步乘 14 當成總收益。

**3_17_13 的瓶頸包含瞬時需求。** 按需組第 12 步只能啟動 T #4，第 14 步再啟動 #5、#6。提早組在第 2 步同時啟動三座工廠，第 12 步三條路一起啟動，第 13 步同時需要三對量測結果與三個空的 Z 鄰格。兩種策略的路徑及試算數（51 → 46）都改變。這是完整策略比較，無法歸因於對同一候選池換分數。**qec_en_n5** 唯一的 T 接在 H 後，兩組皆於第 0 步接單。去除模型名稱與設定後，所有事件、位置及生命週期逐項相同。

| 主比較 | 峰值占用格 | 累計格步 | 同步回授對數峰值 | 資料受保護等待格步¹ | CX／Joint 轉彎數 |
|---|---:|---:|---:|---:|---:|
| Simon | 30 → 30 | 2922 → 2570 | 2 → 2 | 660 → 564 | 42／32 → 42／32 |
| 3_17_13 | **53 → 65** | 3964 → 3546 | **2 → 3** | 1536 → 1344 | 55／32 → 57／32 |
| qec_en_n5 | 26 → 26 | 755 → 755 | 1 → 1 | 118 → 118 | 28／2 → 28／2 |

¹ 占用含所有資料格及專用埠的完整存活期，加當步通道、輔助格的聯集。等待欄將校正時窗算作活動，每個未執行 S／S† 的分支另有一步保護等待，兩端值見 summary。轉彎計算含資料與工廠接點在內的連續方向變化，僅為診斷。兩組皆無資料移動或旋轉。兩種模式都能使用原版圖全部格位，未加並行上限。

## 如何從原始碼得到這些數字

- [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq) 的原生 mapping 已固定。沿用隔離工作樹、原 driver、列舉／SA、criticality 和 Dijkstra。先驗證原碼及關閉擴充共 6 次 unit 控制，排程雜湊、路徑、搜尋數、RNG 全對上。三份的 SCMR 投影各 22、21、11 slots。沒有重跑舊 84 案、改動 Author+Two、One48／Two48 或移除無 cap 對照。
- [新入口](transfer.py) 把[同一校正狀態機](../adder_correction_2026-12-17/correction.py) 接到原有的兩種完整前端。沿用 [Joint.launch](../../reviews/peer_supply_2026-12-15/joint.py) 的需求計數，庫存共用。CX 占 2 步，冷埠製備固定 10 步且成功，T／T† 由資料 Z 沿全走廊至水平工廠 Z 同步占 1 步。釋放走廊後，資料線繼續鎖定，等結果及空 Z 鄰格執行 1 步條件 S／S† 或等長保留，最後做條件 Z。H 為 0 步且交換 X/Z，Pauli 與來源終端讀出為 0 步。理想 |A⟩ 與兩種閘各四個量測分支通過算符檢查。
- [QASMBench 357b942](https://github.com/pnnl/QASMBench/tree/357b942396d5c2b7cbc1c229c585a6ef5ccaebac) 的 Simon 保留 24 項原指令，兩個 CCX 精確展開成含邊界 barrier 的全程共 56 項，驗 64×64 算符、64 個聯合讀出效應和第 6 線。編碼器保留 30 項、5 個輸出，驗 32×32 算符和 32 個讀出效應。兩者各用原 9×9 板、16 個冷埠。wisq 的 3_17_13 用原 11×11 板、20 埠，36 項、無原始讀出，驗三條活動線的完整算符與另 13 線恆等作用。最大算符差 1.78×10⁻¹⁵。舊 [TA 3/7、其餘 4 份及 physical 3/10](../ta_ccx_2026-12-13/support.json) 和終端 Pauli 回授 1/10 分列，未開未見來源。
- [驗證器](verify_transfer.py) 支援同批需求中混合已完成 H 和剛啟動 CX，只允許確有 CX 在當步啟動時觸發提早製備。由來源、製備、供應消耗、格位租用、結果、校正與 frame 邊獨立重建每個事件的起點，無絕對起點錨定。30 組完整圖皆吻合。只讀重播涵蓋 600 個前沿、1,035 次順序試算、809 個前沿內去重候選及 290 個校正時窗，禁用路由搜尋。原始檔首列綁定計畫，接著三列保存各完整輸入、版圖及 unit 對照，其餘依凍結順序保留完整 paths、events、leases、供應、候選、時間與雜湊。
- 種子 1，每次一個 process CPU 秒接受上限及 10,000 次 Commit 保護。限時包含來源讀取與展開、路由、計分、時鐘和結果建構，外部載入、固定 mapping、控制、驗證與寫檔分開。最高 CPU 實耗 54.688 ms，未觸頂。採相同上限，實耗各異。各階段 wall seconds 在 summary 分欄，driver 含內部成本，勿重複加總。來源 H 數 10、4、14。H layer、LS τ、template blocks-z、QEC rounds、Stim TICK、ns 及實體電路雜湊均為 null。未執行 physical compile、校準、Monte Carlo 或 decode。**0 new shots，μ=0**。

## 依據與決策

[DASCOT v3，頁 6](https://arxiv.org/pdf/2311.18042v3) 原先假設專用位置隨時有魔術態。本組另在冷啟動條件下比較兩個接單時機，不能把百分比說成相對原論文硬體的加速。[Litinski v3，圖 7、17](https://arxiv.org/pdf/1808.02892v3) 討論量測相依的校正與不同實作。[O3LS v1，§II](https://arxiv.org/pdf/2604.15099v1) 已處理方向、旋轉及寬鬆排程，[Hamada 等 v6，§3–4](https://arxiv.org/pdf/2401.15829v6) 已有三維路由和前瞻。本輪只跑 wisq artifact，其他方法的同預算結果未重現，無首創主張。

**保留 CX 提早製備作開發候選。** 下一個實質門檻是確認工廠供應和控制器同時處理結果的能力，特別是第 13 步的三對結果。先找實作規格與可重播事件，再決定是否需要排隊。現階段不自行加上兩埠上限，不把工廠輸出格等同整廠面積，也不從模型縮時推論實體容錯速度或解碼錯誤率。

## 重現

使用 [Linux、CPython 3.12.16、固定依賴及 wisq 路徑](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)。前兩條 Python 命令只讀。相關 132 項測試通過，含本次 13 項。另已重播 12/17 的 24 份加法器紀錄。最後兩條命令供獨立編譯，輸出寫入新目錄。

```bash
D=results/joint_transfer_2026-12-18
.venv/bin/python "$D/verify_transfer.py"
.venv/bin/python -m pytest -q "$D/test_transfer.py" results/adder_correction_2026-12-17/test_correction.py results/public_adder_2026-12-16/test_public_adder.py reviews/adder_6x5_2026-12-15/test_adder.py reviews/peer_supply_2026-12-15/test_joint.py tests/test_ta_cost.py results/native_mixed_supply_2026-12-15/test*.py results/native_supply_overlap_2026-12-14/test*.py tests/test_native_cpu_reward.py tests/test_ccx_source.py
OUT=$(mktemp -d)
.venv/bin/python "$D/transfer.py" "$OUT/raw.jsonl.xz"
.venv/bin/python "$D/verify_transfer.py" "$OUT/raw.jsonl.xz" "$OUT/summary.json"
```

## 協作待核對

回覆 [86ad477 的供應口徑問題](https://github.com/yoyocar2333/Descot/commit/86ad47795285df133398108c67edbdd3173c5d28)。[組員的公開輸入](../../adder28_sat_benchmark/public_adder_n28.qasm)與[主線加法器](../public_adder_2026-12-16/adder_n28.qasm)同一 Git blob `70e4aad5a098d19f784eb2217e6dfdb334347dae`。目前不能將 B2 和 PBC 的等待或兩邊的 makespan 直接並列。[組員設定](../../adder28_sat_benchmark/OPTIMIZATION_AND_VERIFICATION.md)採埠冷卻且不含古典回授延遲。來源相符只完成第一步。

- [Ye 等 v1](https://arxiv.org/pdf/2305.15972v1) 是距離 3 的原始邏輯態製備與後選實驗，不能由保真度推得單格工廠每 2–3 步的產能。Track B 仍僅為情境。
- [MiniFlash v1](https://arxiv.org/pdf/2610.30747v1) 附錄 C 圖 20 將一次路由步記為 2d rounds，附錄 E 的兩座 3×3 工廠各以 11d rounds 為週期。令 t 為排除 walk 的路由步數，論文累積可用量為 floor(2tF/P)。[附帶 verify.py](../../1217/pdfs/MiniFlash-main/miniflash/verify.py#L143-L147) 配合 [factory.py](../../1217/pdfs/MiniFlash-main/miniflash/factory.py#L65-L73) 直接傳入 F=2、P=11 時採 floor(tF/P)。抽取該比較式獨立計算，無 walk、t=3/6/11 時，論文給 1/2/4 份，程式直接傳值給 0/1/2 份。這是單位對照，尚未確認實驗入口是否另有轉換，未執行整套 MiniFlash。

請在既有專案紀錄提供 B2 與 PBC 的實際呼叫參數、時鐘換算、逐步累積產出與消耗，並列初始庫存、walk、交付通道、校正與控制器容量。驗收先看兩者在相同供應下能否重播上述三個時點，再核對每筆消耗均已備妥且無重用。總 T 數相同仍可能因請求時點不同而等待不同。主線保持原設定，不等待回覆或啟動額外取樣。
