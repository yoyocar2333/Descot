# 提早製備會讓校正指令塞車嗎？

**同一個五通道控制器能按原時程處理這批已解碼的 ZZ／X 結果。** 在四份已見完整來源、54 筆凍結紀錄中，所有指令和結尾 Z 修正均對上預留時窗。原作者電路提早製備要多一路，6×5 加法器則少一路。沒有挪動事件或取消並行。

[事前固定的控制器與測試 6af67b7](https://github.com/yoyocar2333/Descot/commit/6af67b7f85df2567e736d987ec9782e5d2745278) · [RTL](feedback.v) · [時窗分配與重播](replay.py) · [合成後核對](check_netlist.py) · [逐筆結果](summary.json) · [通道與原始輸出](trace.xz)

## 時間與所需通道

左為按需，右為允許唯一直接 CX 前驅啟動時開始製備。δ = 0，仍保留一步條件校正。**前兩個時間欄沿用已凍結編譯，最後一欄是本次量出的控制器需求。** 加法器列統一朝向，交錯朝向的步數與通道數相同，編譯時間另見原表。

| 完整來源／固定版圖 | Joint time step | Compile time（ms） | 維持時程最少通道 |
|---|---:|---:|---:|
| Simon n6 | 124 → 108 | 27.789 → 26.690 | 2 → 2 |
| wisq 3_17_13 | 102 → 90 | 30.547 → 29.554 | **2 → 3** |
| QEC encoder n5 | 32 → 32 | 6.714 → 6.666 | 1 → 1 |
| adder_n28，SquareSparse | 906 → 822 | 1,577 → 1,891 | 4 → 4 |
| adder_n28，6×5 資料格 | 886 → 822 | 1,069 → 1,158 | **5 → 4** |

[前三份](../joint_transfer_2026-12-18/README_ZH.md)為三次中位數，固定 seed 1、各 1 CPU 秒接受上限，主比較 2 勝 1 平 0 負。[加法器](../adder_correction_2026-12-17/README_ZH.md)每組一次，固定 seed 1、30 CPU 秒上限及 300 秒 driver 保護，兩板各兩種朝向下製備比較 4 勝 0 平 0 負，朝向對照 4 平。兩批均有 10,000 步保護。板間資源不同，重複執行、版圖及 δ 不另算獨立家族。δ = 1、2 也全部重播，6×5 的通道需求均為 4 → 4，其他列需求不變。**五路峰值只出現在 δ = 0 的 6×5 按需組。**

三個可直接查的例子，編號從 0 起算。

- `jobs[6]` 第 13 步收到 #4、#5、#6 三對結果。資料線 1、2、0 分別用輔助格 79、83、25。三路一起發 S 或等長保留，第 14 步分別送出 Z 或恆等。這個時點的 64 組符號全部通過。
- `jobs[36]` 第 541 步同時處理 #161、#253、#257、#334、#335。五路的 1,024 組符號全部通過。若事先只給四路就會擋掉這個原有按需排程。
- `jobs[35]` 為 6×5 交錯提早組。#350 在第 491 步收到結果，通道 2 保存到第 492 步，使用輔助格 67，於 493 放行。這是整批唯一的一步暫存，等待已計入原來的 822 步。

## 與原生 DASCOT 的分界

[wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) 的 mapping、driver、枚舉／SA、路徑 primitive 及 [既有隔離 patch](../native_reward_cpu_2026-12-13/native.diff) 全部保留。先由兩批唯讀驗證器重建 unit-time 基準和完整事件圖，再將 [Joint 校正事件](../adder_correction_2026-12-17/correction.py) 轉為控制字。沒有改動搜尋、評分、預算或 layout。Simon 的兩組試算序列相同，3_17_13 的候選與路徑有變，沿用完整策略比較；本次沒有新增同池打分消融。

普通 QASM、SCMR slot、Joint 邏輯事件、實體編碼電路分層記錄。原生 SCMR 分別為 22、21、11、161、161，Joint 啟動前沿另存 `launch_fronts`。保留 Simon 兩個 CCX 完整展開與六個輸出、3_17_13 全 16 線含 13 條旁觀線及原本無讀出、編碼器五個輸出、加法器 501 項與 28 個讀出。驗證涵蓋來源相依、完整路徑、位置、H 交換邊界、資料生命週期、空格、工廠與校正資源。冷埠製備 10 步且必成功，CX 2、全走廊 Joint 量測 1、校正 1，無任意 cap 或彎折費。此批固定位置，沒有新增 Move 或 Rotate。

**控制器只負責已解碼結果到校正命令。** 每路最多保存一對結果，從 `results_at` 到預約校正結束採左閉右開區間。按到達時間、來源編號排序，重用編號最小的空路。若同時有 k 個區間存活，這種介面至少要 k 路。程式逐筆檢查實際分配等於最大重疊數。五路來自舊資料的需求峰值，供整批共用，未當作硬體上限回灌搜尋。超寬會使整批驗證失敗，沒有略過或自動延後。

結果帶有來源 ID 與資料線標籤。授權帶有預期標籤和輔助格。ZZ 負時按 T／T† 發 S／S†，另一分支保留相同時窗。X 負時於下一邊界送出 Z 指令。結果同時到達與授權可直通，較早到達則暫存。標籤錯誤、重複資料線、覆寫、缺結果授權或輔助格衝突會停止發令直到重置。漏授權與相位方向錯誤由外部逐步比對抓出。排程器仍負責靜態合法性，RTL 沒有代替量測、解碼、資源製備、執行 S 或傳遞後續 Pauli frame。

## 驗證範圍及原始資料

- 30 + 24 筆全過，拒絕 0。4,322 次 T／T† 出現次數包含重複紀錄。每份排程從頭到尾跑四次，各事件輪流覆蓋四種符號。共 216 條時間軸、104,360 個邊界，含結尾排空。另依凍結順序取 1 至 5 路各首個即到即用時點，分別測 4、16、64、256、1,024 種組合，共 4,092 個邊界。這是局部窮舉，全電路未窮舉所有聯合分支。
- Icarus RTL 與 Yosys 合成後的通用邏輯閘各核對同一批 **108,452 個邊界，0 筆不符**。合成共 974 個通用元件，其中 171 個暫存位元、803 個組合元件。網表 SHA-256 為 `1f53a8910f5202dc98c248c0bfce469d7b203d9752030aea1642abb9a9d575a0`。這是功能模擬。尚未做 FPGA 布局布線、時序收斂或硬體實測。
- 這次控制字及測試向量產生 48.255 ms，RTL 編譯 18.885 ms，模擬 1.654 秒。合成後獨立重核的 Yosys 合成、網表編譯、模擬各 0.151、0.052、13.286 秒。序列化與母批驗證另計，這些時間不加進先前的 DASCOT compile time。原 routing、scorer、lowering 及總編譯分欄見[三來源逐次計時](../joint_transfer_2026-12-18/summary.json)及[加法器逐次計時](../adder_correction_2026-12-17/summary.json)。
- [完整路徑與事件 A](../joint_transfer_2026-12-18/raw.jsonl.xz)及[B](../adder_correction_2026-12-17/raw.jsonl.xz)由原 summary 的 SHA-256 綁定。新摘要逐筆列 source、plan、profile、timeline 雜湊。`trace.xz` 解壓首行為 JSON 分配表，之後依 54 筆各四次、局部窮舉順序每行一個十六進位輸出，最高位 fault，其下由低至高每通道 44 位，含 27 位指令、16 位結尾動作、1 位暫存狀態。未壓縮內容雜湊記於 `trace_sha256`。
- RTL 測試每個 Joint 時間邊界送一個向量。LS τ、H layers、template blocks-z、QEC rounds、Stim TICK 皆為 null，沒有實體時鐘轉換。沒有新增 DASCOT 搜尋、實體編譯、Monte Carlo 或 decode。**0 new shots，μ = 0**。不外推至未見家族或完整解碼錯誤率。

## 重現

從 repository 根目錄依[既有環境](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)準備 CPython 3.12.16、固定 59 個套件與外部 wisq。另在 Debian 13 amd64 暫存目錄解開兩個固定套件，不需修改系統。預設重播只讀，若要另存可給 replay.py 一個尚不存在的輸出目錄。

```bash
set -eu
D=results/feedback_rtl_2026-12-19
W=$(mktemp -d)
curl -fsSL https://deb.debian.org/debian/pool/main/i/iverilog/iverilog_12.0-2+b1_amd64.deb -o "$W/iv.deb"
curl -fsSL https://deb.debian.org/debian/pool/main/y/yosys/yosys_0.52-2_amd64.deb -o "$W/ys.deb"
echo "febe027d2d3f5a7e570844d55758339ab5490acc09f404f214a8719d89d07056  $W/iv.deb" | sha256sum -c -
echo "c950e58a1f554546a91602e5124eb05019a92040e57b0aaa43cf33b032ee9c40  $W/ys.deb" | sha256sum -c -
dpkg-deb -x "$W/iv.deb" "$W/iv"
dpkg-deb -x "$W/ys.deb" "$W/ys"
export IVROOT="$W/iv/usr" YSROOT="$W/ys/usr"
.venv/bin/python -m pytest -q "$D/test_feedback.py"
.venv/bin/python "$D/replay.py"
.venv/bin/python "$D/check_netlist.py"
```

新增 11 項測試，連同[上批 132 項相關測試](../joint_transfer_2026-12-18/README_ZH.md#證據與重現)共 **143 通過**。未跑全庫。重播另一次逐位對回已發表輸出，牆鐘時間不列為相等條件。

## 研究判定

[DASCOT v3 p.6](https://arxiv.org/pdf/2311.18042v3) 假設專用位置常備魔術態。[Litinski v3 圖 7、17](https://arxiv.org/pdf/1808.02892v3) 已有量測相依校正，[O3LS v1 §II 圖 3](https://arxiv.org/pdf/2604.15099v1) 已處理邊界和旋轉，[Hamada 等 v6 §3–4](https://arxiv.org/pdf/2401.15829v6) 已有前瞻路由。這次只驗證 wisq 衍生的 Joint 時程與一種回授實作，未重現另外三者的整套編譯器或主張首創。

保留提前製備為開發候選。下一步要把逐埠工廠輸出與每次請求、消耗對齊，並驗證已解碼對能否在指定邊界送達。未有供應或解碼端實作證據前，維持原本無 cap 對照與 TA 預設，不因這個五路設計更改排程成本。
