# T 閘等到回授才能放行，提前製備還能省多久？

在完整 QASMBench `adder_n28` 上，**把製備提前到直接前驅 CX 啟動時，仍可省 64–84 個模型時間步**。每個 T／T† 都保留一個條件校正步。分別固定版圖和初始方向，主比較四組皆縮短。相同供應策略下，改成交錯方向四組全平。這是一個已見開發來源。

[原碼接點](../../patches/wisq-native-ta-cost-v1.patch) · [本次改動](correction.py#L34-L78) · [事前凍結](https://github.com/yoyocar2333/Descot/commit/27e44e052266b66d75d0bc1ce61c3b948518935e) · [設定及雜湊](freeze.json) · [結果](summary.json) · [全量紀錄](raw.jsonl.xz) · [重播器](verify_correction.py)

## 主比較

每格由按需製備指向提前製備。時間步從冷啟動至全部 28 個量測完成。控制器額外延遲 δ = 0，仍須等量測完成，校正占一格空的 Z 鄰格及資料格一步。編譯列為一次完整 warm compile 的 wall seconds，固定位置後起算。

| 版圖與初始 Z 方向 | time step | compile time（秒） |
|---|---:|---:|
| 原生 SquareSparse，統一 | 906 → 822 | 1.577 → 1.891 |
| 原生 SquareSparse，交錯 | 906 → 822 | 1.658 → 1.519 |
| 6×5 資料格，統一 | 886 → 822 | 1.069 → 1.158 |
| 6×5 資料格，交錯 | 886 → 822 | 1.475 → 1.076 |

在原生板省 84 步（9.27%），6×5 省 64 步（7.22%）。編譯時間有增有減，一次量測不足以判定編譯加速。兩板分別為 15×15／28 埠和 13×11／8 埠，資源不同，不跨板歸因。6×5 僅借用[同學的格位與工廠配置](../../reviews/adder_6x5_2026-12-15/README_ZH.md)。兩板資料位置都沿用原生 mapping。

### 為什麼省得下來

以展開後的第一個 T† 為例，八次主編譯都先執行 CX 17，區間為 [4,6)。按需組從第 6 步開始製備，提前組從第 4 步開始。第 18 項 T† 的聯合量測分別在 [16,17) 和 [14,15)，校正在 [17,18) 和 [15,16)。**後繼 CX 19 要等到第 18 和第 16 步才能開始**。兩組都保留量測與校正，只改變工廠何時能接單。

全電路效益要看相依匯合。原生板、統一方向的一條最長鏈，按需組為 CX 214、製備 570、聯合量測 61、校正 61，合計 906。提前組為 98、600、62、62，合計 822。兩條鏈經過不同事件，數字是各自鏈上的時間貢獻。每組都做了 168 次製備。直接把每次提前的兩步相加會高估收益。

## 相對原始 DASCOT，哪些沿用、哪些改動？

1. [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq) 的 mapping、driver、列舉／SA、criticality 與 Dijkstra 仍在使用。隔離工作樹只套用原有 32 行時鐘接點。`correction.py` 繼承[公開加法器 Clock](../public_adder_2026-12-16/public_adder.py) 與 [Joint](../../reviews/peer_supply_2026-12-15/joint.py)。原碼和關閉擴充兩版本都重現兩板各 161 SCMR slots 與作者 3_17_13 的 21 slots，六份路徑、搜尋計數、RNG 和 schedule hash 均相符。SCMR 僅投影 CX/T 類。舊 One48／Two48、Author+Two、無 cap 和逐格 TA 結果均原封保存。
2. **新增回授等待和條件校正。** [source](correction.py#L41-L53) 在一次聯合 ZZ 完成、資源 X 讀出後釋放整條走廊和工廠，保留資料相依。每個內部結果有獨立識別碼，與來源的兩個古典暫存器分開。[settle](correction.py#L55-L78) 在結果可用時，依就緒時間和來源 ID 順序找編號最小的空 Z 鄰格。若都被占用，資料繼續受保護並等待，其他線可執行。這會改變後續可選的原生前沿和路徑。沒有預看量測結果或事後替舊深度加常數。
3. 理想 |A⟩，T† 先在資源上做 X。ZZ 為負才施作 S 或 S†，另一分支在同一資源時窗等待。資源 X 讀出為負時再做零步 Z，然後才放行。這是固定時窗政策，對兩分支保留相同時程。沒有把 168 個時窗當成必然執行 168 個 S。沿用[分支算符驗證](../../reviews/peer_supply_2026-12-15/audit.py#L17-L35)，兩種閘各四個理想分支的 Kraus 算符均等於目標閘乘上模長 1/2 的係數，最大殘差 1.12×10⁻¹⁶ 以下。未取樣。
4. 保留助教表的 CX 2、製備 10、S／S† 1、H 0 且交換 X/Z、Pauli／初始化／讀出 0。Joint 是獨立方案，假設 T／T† 一步聯合量測占資料 Z 端、完整中繼走廊及工廠 Z 端。資料位置固定，無 Move 或 Rotate。工廠皆冷啟動、每埠一份、確定成功，含等待與消耗，無任意長度、並行或轉彎上限。控制器可同時處理所有已完成量測。整廠實體面積、長走廊容錯性與回授延遲均未校準。

## 對控制器延遲、初始方向和資源的敏感度

額外延遲 δ 用相同模型步表示，從量測完成算至結果可用。以下仍為按需 → 提前。兩種初始方向各自重跑，得到相同完工時間。完整編譯秒數及分項逐筆見 [summary](summary.json)。

| δ | 原生 time step | 6×5 time step | 供應勝／平／負 | 交錯方向勝／平／負 |
|---:|---:|---:|---:|---:|
| 0，主比較 | 906 → 822 | 886 → 822 | 4／0／0 | 0／4／0 |
| 1，敏感度 | 1,069 → 941 | 1,068 → 940 | 4／0／0 | 0／4／0 |
| 2，敏感度 | 1,132 → 1,004 | 1,132 → 1,004 | 4／0／0 | 0／4／0 |

- 重播[舊即時校正八組](../public_adder_2026-12-16/README_ZH.md)全部相符。舊原生按需 864 → 848 的交錯優勢，在計入校正成本下消失。交錯仍讓單中繼格 CX 在主比較由 12 增為 15、另一板由 8 增為 11。一次 CX 始終占兩步。沒有為 L-turn 加權。
- 原生統一方向主比較全資料保護等待由 24,252 降至 21,900 格步，峰值占用同為 106 格，總占用 54,308 → 49,344 格步。峰值與總量包含全程保留的資料和工廠格，加各步實占的走廊和校正鄰格。等待欄 `idle_all_active` 把保留時窗計為忙碌，實際無須校正的每一窗可另加一個資料等待步，最多再加 168，見 `idle_all_padded`。回授等待本身已計入。
- **唯一一次額外等鄰格可在局部避免。** 24 組的 4,032 個校正時窗中，6×5 交錯提前組 δ=0 的 T 350 於第 491 步等了一步。T 349 先挑了 67，T 350 的另一側 65 是專用工廠。只讀[鄰格檢查](test_correction.py#L125-L145)確認當時 T 349 可選 67 或 69，T 350 僅可選 67，所以可同時分配 69 與 67。舊路徑與兩筆並行 T 都保留。此為事後局部見證，沒有用它改寫結果或宣稱全程能再省一步。

## 實驗範圍與重播

[公開原檔](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/large/adder_n28/adder_n28.qasm) SHA-256 `18ffaae6478e1b9ab873e12035cb3071d826e27d4f51d1c77ec6685206b3a3cf`。117 項原指令，24 個 CCX 逐塊驗證 8×8 算符，最大差 4.45×10⁻¹⁶ 以下。展開 501 項含 195 CX、96 T、72 T†、48 H、13 X、49 barrier、28 次量測。所有 q[i] 對應 meas[i]，保留另 28 個未寫入的古典位元。沒有把普通 QASM、SCMR 投影、抽象 LS 時序或實體編碼電路混算。這批開發來源模型完成 1/1，實體資格 0/1。既有 TA 3/7、physical 3/10、拒絕記錄與未見家族維持原狀。

使用 12/16 原生位置（mapping seed 1001），seed 1，每組上限 30 CPU 秒、driver 300 wall 秒、10,000 模型步，固定順序各一次。完整 24/24，拒絕 0，最高實耗 1.950 CPU 秒以下。單次編譯含來源展開、原生路由、評分、時鐘與記錄，排除匯入、映射、控制、寫檔與驗證。routing 扣除時鐘、評分及觀察時間，時鐘含可行性試探，driver 為含子項的總時間。實耗和全程候選池可變，僅作整體策略對照。未做同池換分、實體編譯、校準、Monte Carlo 或解碼。LS τ、實體 H layers、template blocks-z、QEC rounds、Stim TICK、ns 及未執行階段均不換算。μ=0，**0 new shots**。

[驗證器](verify_correction.py) 以線序、製備啟動、供應配對、格位租用、回授和校正建立每組 1,173 個節點，不以已知起點或 Commit 鏈強迫對齊。24 組各節點最長路徑皆重建原起點，另逐步重播 6,009 個前沿、33,059 次順序試算與 17,841 個前沿內去重候選。原始檔首列為控制，後續依設定各一列，含完整 paths、events、leases、資料生命週期、供應、候選、seed 所對應的計數及計時。每組源碼、設定、位置、排程、時間模型、事件與圖的雜湊分存 freeze 和 summary，父批次沿用其固定清單。

使用 [Linux CPython 3.12.16 與固定依賴](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)，從 repository 根目錄執行。第一、二條 Python 指令只讀，相關測試 119 項通過。最後兩條會在空目錄輸出新結果，編譯秒數會隨機器改變。

```bash
D=results/adder_correction_2026-12-17
P=results/public_adder_2026-12-16
.venv/bin/python "$D/verify_correction.py"
.venv/bin/python -m pytest -q "$D/test_correction.py" "$P/test_public_adder.py" reviews/adder_6x5_2026-12-15/test_adder.py reviews/peer_supply_2026-12-15/test_joint.py tests/test_ta_cost.py results/native_mixed_supply_2026-12-15/test*.py results/native_supply_overlap_2026-12-14/test*.py tests/test_native_cpu_reward.py tests/test_ccx_source.py
OUT=$(mktemp -d)
.venv/bin/python "$D/correction.py" "$OUT/raw.jsonl.xz"
.venv/bin/python "$D/verify_correction.py" "$OUT/raw.jsonl.xz" "$OUT/summary.json"
```

## 依據及決策

重新核對 [DASCOT v3，2025-04-28，頁 6](https://arxiv.org/pdf/2311.18042v3) 假設專用位置總有魔術態，本次另外比較確定性冷啟動下兩個觸發點。[Litinski v3，2019-02-03，圖 7、17 與頁 19](https://arxiv.org/pdf/1808.02892v3) 說明依量測結果決定 Clifford 校正及避免古典延遲的其他作法。固定校正時窗是本實驗的保守選擇，一步 S 取自[助教成本表實作](../../ta_cost/profile.json)，δ=0/1/2 是情境值。[O3LS v1，2026-04-16，§II](https://arxiv.org/html/2604.15099v1) 已考慮方向、移動與寬鬆排程，[Hamada 等 v6，2026-04-06，§3.3、4](https://arxiv.org/pdf/2401.15829v6) 已有三維路由與前瞻。這輪只執行 wisq artifact，未重現其他論文的同預算結果，不主張首創。

**保留提前製備供後續驗證。** 下一步先在其他已見、能完整展開的含 T 公開來源，用同一套分支時序與原生對照重驗，再以有 backend 依據的供應、控制器與校正資源校準。無跨家族、物理加速或解碼改善推論。暫不為單次鄰格衝突改搜尋器。
