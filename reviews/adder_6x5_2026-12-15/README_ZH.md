# 6×5 交錯邊界能增加單格 CX，這組工廠已決定完工時間

**採納同學的座標和交錯初始方向，作為優先開發測例。** 這個案例能抓出 H 後用錯端口的問題，也能測出排程何時受 T 供應限制。保留原生 DASCOT 對照與原公開 benchmark。未把這份同名電路列為公開加法器，未把 46 拍當作完整電路基準。

[同學版本](https://github.com/yoyocar2333/Descot/tree/0d15307785ea3cabe63b443e1079aed04e8e59ed/placement_for_adder_transferrable/verify_output/6x5_noRotate) · [凍結](https://github.com/yoyocar2333/Descot/commit/eddc1cd045afaf264fbb5335371d666fd4b81db0) · [原路徑核對](peer.py) · [接原生路由器](adder.py) · [獨立重播](verify_adder.py) · [原始紀錄](raw.jsonl.xz)

## 固定座標，重排全部 243 閘

同一張 13×11 板，6×5 指資料格陣列。固定 28 個位置、空出 (1,1) 和 (11,9)、8 個單埠工廠。統一組起始 Z 在上下，交錯組由相鄰格輪流取上下或左右。**兩組每次 H 都交換 X/Z**，全程不移動、不做幾何 Rotate。初始邊界可選且免成本是模型假設。保留原 driver、enumeration/SA、criticality 與 Dijkstra。只載入同學的 placement，未沿用其排程優先權。

| 供應方式 | 初始方向 | 完整 time step | compile time（秒） |
|---|---|---:|---:|
| 需求就緒才製備 | 統一 | 143 | 1.1934 |
| 需求就緒才製備 | 交錯 | 143 | 1.4923 |
| 可在前驅 CX 啟動時製備 | 統一 | 143 | 1.3054 |
| 可在前驅 CX 啟動時製備 | 交錯 | 143 | 1.1916 |

- **單格有效。** 按需組 112 個 CX 中，使用一格中繼的次數從 10 增到 19。提前組從 10 增到 18。事後加總所有 CX 的中繼格數，分別為 608 → 618、614 → 604。其他路徑繞遠時，直連增加仍可能讓總長上升。沒有給 L 轉彎加權。
- **四組都達到供應下限。** 冷啟動、無預存、每廠一次只能有一態，製備 10 步，T 使用整條 ZZ 走廊和工廠 1 步，同廠無法重疊兩者。98 個 T 至少有一廠要做 ⌈98/8⌉ = 13 次，故完工至少 13 × 11 = **143** 步。逐廠核對均為兩廠各 13 次、六廠各 12 次。這只適用於這個模型。固定供應政策比較交錯對統一各為 0 勝 1 平 0 負，固定方向比較提前對按需亦然。共一個來源。
- **必須說明出口。** 上表兩側工廠 (0,5)、(12,5) 固定採上下 Z，其餘六座左右 Z。這是額外建模，並未證明實體可行。另保留原 Joint 全水平出口控制（交錯、按需）。側邊唯一水平鄰格分別被 q18 和 q14 占用。兩座仍持有 ready 庫存，策略在 241/243 停止，#222 和 #226 未做，失敗耗時 1.5315 秒，完工時間 null。不能據此判定其他策略皆無解。預先登錄 5 組，4 完成、1 拒絕。
- **只計暖機後單次編譯。** 同 seed 1、每次上限 30 CPU 秒和 10,000 模型步，不重試，無路長上限。含讀入、原生搜尋、時鐘、記錄，排除初次匯入、固定 placement、控制、寫檔及驗證。同學 placement 另耗 9.1483 秒。路由、評分、時鐘與記錄拆分見 raw 的 timing。實耗 CPU 和全程候選池不同，不能推論編譯加速或純評分效果。

## 為何不能直接採納 46 拍

1. **一格是空間，CX 仍為兩步。** 例如同學 Tp=3 的 #27 在第 2 步由 q3 (9,3) 經 (10,3) 接到 q8 (11,3)，控制 Z 和目標 X 均可水平接觸。反例 #26 在第 6 步由 q0 (3,3) 經 (3,2) 向上接 q5 (3,1)。#7 的 H 已將 q0 的 Z 改為水平，這條舊路徑不合法。編號從 0 起。互換控制與目標也須重新檢查。
2. [前處理器](https://github.com/yoyocar2333/Descot/blob/0d15307785ea3cabe63b443e1079aed04e8e59ed/placement_for_adder_transferrable/preprocessor.py#L170-L218) 計算 req_basis，將 H 放進 zero_tick_gates。[靜態排程器](https://github.com/yoyocar2333/Descot/blob/0d15307785ea3cabe63b443e1079aed04e8e59ed/placement_for_adder_transferrable/verify_output/6x5_noRotate/lattice_6x5_scheduler.py#L303-L397) 從 routable_ops 取 ready，H 分支收不到 H，選路直接用初始方向。重現原腳本 Tp=1…6 為 46、48、46、51、62、74 拍。原 [VERIFY PASS](https://github.com/yoyocar2333/Descot/blob/0d15307785ea3cabe63b443e1079aed04e8e59ed/placement_for_adder_transferrable/placements/verify_6x5_noRotate.py#L994-L1003) 檢查拍數，違規字串斷言含 `or True`。建議將 H 當有依賴的零時事件，或直接消費 req_basis，二擇一以免翻兩次。
3. [保存的兩組原路徑](peer.json.xz) 都完成 210 個可路由操作、0 個 H 事件。按完整 QASM 線序插回 33 個 H 核對，Tp=1、3 各有 76/112 個 CX 和 64/98 個 T 資料端不符。原單格 CX 分別 54、56，**各有 16 條符合**。這是舊路徑核對，重新選路後數字可變。兩組最後操作的半開區間終點都是 45，迴圈另計完成確認拍。原模型起始即有庫存，使用後隔 Tp 可用，不限制工廠出口方向。46 與 143 無法相除比較。
4. [小組來源](https://github.com/yoyocar2333/Descot/blob/0d15307785ea3cabe63b443e1079aed04e8e59ed/placement_for_adder_transferrable/adder_n28_clifford_t.qasm) 有 112 CX、98 T、33 H，無量測或 classical bits。[QASMBench 原檔](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/large/adder_n28/adder_n28.qasm) SHA256 `18ffaae6478e1b9ab873e12035cb3071d826e27d4f51d1c77ec6685206b3a3cf`，有 13 X、51 CX、24 CCX、1 barrier、28 量測。沒有可核對的轉換與等價證明。後續公開評估要保留這些操作和輸出。
5. [wisq SquareSparse](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/architecture.py#L64-L83) 在 28 線、all_sides 為 15×15、36 資料候選格、28 工廠位。同學另有 corner 搜尋、seed 2026、多次重啟及直連優先分數。兩者共享隔格放置的形式，並非只改初始方向。不能拿上表宣稱改進原生 mapping。

## 追溯與重播

[freeze.json](freeze.json) 固定 peer 五檔 SHA256、程式、來源與映射組合、wisq revision、依賴、時間設定、順序與停止規則。編譯才建立隔離工作樹。原生和關閉時鐘的修補版在同一 CX/T 投影均為 28 SCMR slots，完整 schedule SHA256 `b6a2f5578528f73ac167266eeb40e3af8f3d046fc086c6ba81ce30b748c9d348`、次數及 RNG 相同。raw 第一列為控制，後五列依凍結順序。成功紀錄重播全線順序、資源租用、閒置、供應、校正、端口及 3,489 個前沿內去重候選。保留失敗前綴，不作完整回放。

沿用[既有 Joint 模型與文獻](../peer_supply_2026-12-15/README_ZH.md)，理想 magic state、X 讀出與條件 S、Z 校正假定即時完成。無實體距離認證。H 事件 33，實體 H layers、LS τ、template blocks-z、QEC rounds、Stim TICK、ns 皆 null。0 new shots，μ=0。舊 TA、physical、held-out 分母和預設策略不變。停止在此案例追求更短時間，下一步在保留公開原始輸出的來源上檢驗是否存在超過供應下限的排程空間，先確認工廠出口與校正協議。

使用 Python 3.12.16、freeze 內固定套件及[既有環境](../../results/native_mixed_supply_2026-12-15/README_ZH.md)。前兩條 Python 指令只讀，85 項相關測試通過，含本批 8 項。初次測試匯入同名舊 check，將新驗證器改為專用名稱後通過，未重跑編譯或修改舊程式。最後兩條在新目錄複現計時。另可將同學 commit 的 placement_for_adder_transferrable 路徑傳給 peer.py，第二參數填未使用的輸出檔名。

```bash
D=reviews/adder_6x5_2026-12-15
.venv/bin/python "$D/verify_adder.py"
.venv/bin/python -m pytest -q $D/test_adder.py reviews/peer_supply_2026-12-15/test_joint.py tests/test_ta_cost.py results/native_mixed_supply_2026-12-15/test*.py results/native_supply_overlap_2026-12-14/test*.py tests/test_native_cpu_reward.py tests/test_ccx_source.py
OUT=$(mktemp -d)
.venv/bin/python "$D/adder.py" "$OUT/raw.jsonl.xz"
.venv/bin/python "$D/verify_adder.py" "$OUT/raw.jsonl.xz"
```
