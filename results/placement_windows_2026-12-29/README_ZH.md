# 固定算位後，哪些延遲能靠路由消除？（2026-12-29）

**結論**　兩個原生 placement 的完整電路都已達 96 個助教模型步。Compact 另有 12 種分配可各省 1 步，另 40 種至少要 98 步。前一種延遲可以讓 S† 避開 CX 的路徑來消除，後一種來自無法同時鋪設兩條 CX 路徑。這個區分能判斷何時值得繼續搜尋。**維持原生預設**，新增檢查只作離線驗證。

[事前凍結](https://github.com/yoyocar2333/Descot/commit/70f03d71accf37a36129002cc67c9d4fc4d96df2) · [完整數據](summary.json) · [逐筆事件與路徑](raw.jsonl.xz) · [程式入口](experiment.py) · [環境與雜湊](manifest.json) · [結果索引](../README.md)

## 同一 placement 還可以縮短嗎？

以 [QASMBench 完整來源](../../benchmarks/public_2026-11-02/qasmbench/error_correctiond3_n5.qasm)的兩份[原生設定](../ta_complete_2026-12-09/README_ZH.md)為起點。在各板原本占用的 5 格上窮舉 5! 種邏輯位元分配。每一對都固定相同分配、朝向起點、板形與保留格。Compact 是 7×5、保留 10 個工廠格，SquareSparse 是 9×9、保留 16 格。兩板不互當同資源對照。240 對全部納入，拒絕 0 對。這是同一個已見電路的開發分析，沒有 240 個獨立來源。

表中左側為原生 criticality 搜尋接既有助教時鐘，右側再加本次並行判定與必要時的完整事件重排。步數取全電路完成時間的平均，編譯時間取各板 120 次的中位數。兩個原生分配也計在分母內。

| 板形 | 助教 time step | compile wall（ms） | compile CPU（ms） | 勝／平／負 |
|---|---:|---:|---:|---:|
| Compact | 96.767 → 96.667 | 24.73 → 26.90 | 24.73 → 26.90 | 12／108／0 |
| SquareSparse | 96 → 96 | 30.85 → 33.05 | 30.85 → 33.04 | 0／120／0 |

Compact 平均只省 0.10 步（約 0.10%）。兩板的編譯中位數都增加約 2.2 ms。逐筆只計一次，不能推論計時差的顯著性。遇到平手直接保留整份原生排程，這解釋了為何零負。此批未改 mapper，也未在 120 個分配中挑最佳者取代原生結果。

為了看出原始 SCMR 深度遺漏了什麼，按 unit-time 分組後再看同一分配的助教時間。

| 板形 | SCMR slots | 96 → 96 | 97 → 96 | 98 → 98 | 99 → 98 |
|---|---:|---:|---:|---:|---:|
| Compact | 48 | 50 | 6 | 0 | 0 |
| Compact | 49 | 21 | 3 | 37 | 3 |
| SquareSparse | 48 | 120 | 0 | 0 | 0 |

Compact 的 64 個 49-slot 分配中，24 個仍可排到 96 步。只依 slot 數篩掉這一組會漏掉這 24 個同樣可達下限的分配。三個 99 → 98 的分配同時存在可解的一步衝突和不可解的兩步延遲。

## 如何確認下限與可行排程相符

1. [windows.py](windows.py) 由完整相依圖求傳遞閉包。q2 上的 48 個 CX 必須依序執行，每個占 2 步，合計至少 96 步。其他正耗時閘只有三個，相互有序。以來源 0 起算，S† #20 只可能與 #13、16、19 重疊，CX #94 只可能與 #93、98、101 重疊，S† #110 只可能與 #103、106、109 重疊。
2. 各閘使用該線先前 H 次數的奇偶決定 X/Z 方向。S† 占一個空 Z 鄰格一整步，逐一試所有候選。CX 從控制 Z 到目標 X 並占完整路徑兩步。先試原生最短路的兩種先後次序，失敗時列舉第一條簡單路徑，每個前綴用 BFS 檢查第二條還通不通。若已不通，延長第一條只會再占格。
3. 沒有任何可行搭檔時，連部分重疊都不可能，因為路徑及占格在操作期間固定。這些側閘彼此也不能重疊，故各自全長可加到下限。只有 Compact 的 40 個分配讓 #94 的三個選項全失敗，需多付 2 步。其餘下限都是 96 步。
4. 對每個下限都提供達到該值的完整排程。需縮短時選第一個合法搭檔，無搭檔就排在該區間前，透過既有 TileClock 的 local、launch、commit、finish 重建。逐筆檢驗結果等於下限才接受。若區間重疊、來源結構或閘集合不符，不能套用此證明。
5. [flow.py](flow.py) 另由後繼關係重建九對，直接以座標及 H 奇偶求端口，用 PySAT Glucose3 做兩條單位流的頂點容量判定。容許同一格進出，S† 的流可截成第一格。**2,160／2,160** 一致，2,020 可行，140 不可行（#20 有 8、#94 有 128、#110 有 4）。逐一驗證路徑節點、相鄰性、端口與互斥。不可行的配對數和整個區間無搭檔的分配數必須分開看。

## 省下的一步來自哪裡？

[事後鎖路重播](isolate.py)固定所有 49 條原生 CX 路徑及 #110 輔助格，拿掉 #13 前的一步空檔，讓後續 CX 統一提前一步。只調整 #20 的占格或時機，重新檢查完整事件與輸出。以下是[全部 12 例](isolate.json)中的兩例，座標按 q0 至 q4 列出，格號由零開始逐列編號。

- **8 例可換鄰格**。分配 `[12,22,8,26,10]` 原本 #20 在 [8,9) 使用格 9，擋住 #13 的路徑 `[23,16,9]`。改用格 11 後 #13 可在 [8,10) 執行，97 → 96。
- **4 例可晚做 S†**。分配 `[22,8,12,26,10]` 的 #13 同時用到格 9 和 11。讓 #20 維持格 9，改在 [10,11) 與避開格 9 的 #16 重疊，97 → 96。

12 例均達同一下限。這證明原 CX 路徑已足夠，沒有判定解法唯一，也沒有把事後重播計入事前比較。

## 原碼、預算與可主張範圍

- 從乾淨的 [wisq 97c12a5](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca) 建隔離 worktree，依序套用原有 [trace](../../patches/wisq-native-trace-v1.patch) 與 [TA clock](../../patches/wisq-native-ta-cost-v1.patch) 小 patch，合計只在 sarouting.py 增 32 行。本次新增的是原生搜尋後的檢查與排程重建。兩臂沿用 sim_anneal_route、enumeration／SA、mapping、route_gate、criticality 及 [original 模式](../../saturation.py)的狀態種子。沒有新增 reward、資源上限或 One48／Two48 測試。未重開 Author+Two。
- 先跑 240 組未修改與關閉時鐘的 unit 對照，核對路徑、序列、計數及 RNG，兩個原生分配的 SHA-256 分別重現 `83258390710bed4720554eda3b46875975121d78a04cd530667f4abf9cbcebba`、`d0d4beb136a7accd3cdb91f581828fa2238c45ec9ae6ef6350353f97b25b3142`。再跑 480 次計時編譯，每對兩臂的原生搜尋和初始事件必須完全相同。由板名、格序、SCMR、原生助教步數與完整事件 hash 重算的 240 列摘要和 [design.json](design.json) 的 prior_table_sha256 相符。前表只供重現，未拿舊機器的時間比較。
- 固定 seed 1，依字典序排列，逐對交換先跑的臂。每臂從解析到完整排程，含重跑原生 driver，不含匯入、事前固定 placement、I/O、獨立驗證。兩臂遵守相同的 1 CPU 秒及 5 wall 秒**回傳後驗收上限**，無中途搶占，不代表 CPU 消耗相同。driver timeout 300 秒，模型安全界 10,000 步。超額或核對失敗即停，無補跑、無刪例。unit 核對另耗 2.228 秒，獨立驗證另耗 8.603 秒。
- [raw.jsonl.xz](raw.jsonl.xz) 每列依序是板形、格序與紀錄。unit 為原始 slots 及路徑，native_search 留下原生搜尋，baseline 存完整時鐘與等待，proof.trials 存九對判定，嚴格縮短才有 replacement。timing 各臂的 native_routing_exclusive_s、scorer_s、lowering_s、pair_analysis_s、other_s 合計為 compile_wall_s。lowering 含原生時鐘與重建，driver_inclusive_s 為重疊計時，不再相加。CPU 獨立列欄。bend 只數路徑內相鄰邊方向改變，無時間或分數權重。
- 保留 49 CX、62 H、2 S†、1 id、5 量測及全部線路與經典輸出。驗證依賴、位置、H 零步切換、占格、等待、完整生命期、10 個帶符號的 Pauli 生成元與 32 個精確理想輸出機率。此來源沒有 T 或回授，不使用原[成本表](../../ta_cost/profile.json)的供應、傳送與校正假設。原[支持與拒絕清單](../ta_complete_2026-12-09/support.json)不變。此窮舉僅證明固定位置、不另發 Move／Rotate、指定閘集及上述相依結構的助教模型最短時間。SCMR、助教時間分列。LS τ、H layers、template blocks-z、QEC rounds、Stim TICK、ns 與實體時間均為 null。沒有產生實體編碼電路、DEM、抽樣或解碼。μ = 0，0 new shots。

原文對照採用 [DASCOT v3 §4](https://arxiv.org/pdf/2311.18042v3) 的放置衝突估計與路由分工、[O3LS v1 Fig. 4](https://arxiv.org/html/2604.15099v1) 的位置及朝向選擇、[Hamada 等 v6 §3.5.4](https://arxiv.org/html/2401.15829v6) 的前瞻與尋路，以及 [Litinski, Quantum 3, 128, p. 3](https://quantum-journal.org/papers/q-2019-03-05-128/pdf/) 的近似時間尺度。這裡只執行上述 wisq 版本與本庫擴充，其他方法的可執行版本與同資源表現尚未重現。沒有把方向感知或前瞻視為新穎性。

## 重現與下一步

從 repository 根目錄依[既有設定](../native_supply_overlap_2026-12-14/README_ZH.md#證據與重現)準備 CPython 3.12.16、[鎖檔](../../requirements-lock.txt)、相鄰的乾淨 `../external/wisq`。先重播下列三項，最後一項選用全新路徑重新編譯，計時允許不同。

```bash
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
V=.venv/bin/python
W=results/placement_windows_2026-12-29
"$V" "$W/experiment.py"
"$V" "$W/isolate.py"
"$V" -m pytest -q "$W/test_windows.py"
fresh=$(mktemp -d)
"$V" "$W/experiment.py" --run "$fresh/out" "$fresh/wisq"
```

重播通過，新增 10 項含 2×2 上 256 種端點組合、需要繞道的反例、邊界與事件破壞測試。先以 [12/28 保存訊號](../consumer_slack_2026-12-28/README_ZH.md)重播原 24 份排程及 68,020 個邊界。其舊追蹤工作保留，依最新回饋優先驗證基礎 placement／routing。

下列兩個程序各通過 222 和 21 項。沿用[工具版本](../feedback_rtl_2026-12-19/README_ZH.md#重現)，IVROOT 與 YSROOT 各指到包含 bin 的 usr 目錄。新增的 [conftest.py](conftest.py) 隔離兩個同名 experiment.py。另有既有測試共用的 router 名稱衝突，合在單一程序跑會有 9 項失敗，僅用 12/11 事件圖與 12/14 供應測試也會觸發 fresh module namespace 保護。故保留保護並分程序執行，未跑全庫。

```bash
"$V" -m pytest -q "$W/test_windows.py" \
 results/consumer_slack_2026-12-28/test_slack.py results/port_target_2026-12-27/test_target.py \
 results/online_issue_2026-12-26/test_online.py results/cx_boundary_2026-12-25/test_boundary.py \
 results/joint_trace_2026-12-24/test_retime.py results/interface_deadlines_2026-12-23/test_deadlines.py \
 results/registered_feedback_2026-12-22/test_pair.py results/port_delivery_2026-12-21/test_delivery.py \
 results/cold_retry_2026-12-20/test_retry.py results/feedback_rtl_2026-12-19/test_feedback.py \
 results/joint_transfer_2026-12-18/test_transfer.py results/adder_correction_2026-12-17/test_correction.py \
 results/public_adder_2026-12-16/test_public_adder.py reviews/adder_6x5_2026-12-15/test_adder.py \
 reviews/peer_supply_2026-12-15/test_joint.py tests/test_ta_cost.py \
 results/native_mixed_supply_2026-12-15/test*.py results/native_supply_overlap_2026-12-14/test*.py \
 tests/test_native_cpu_reward.py tests/test_ccx_source.py
"$V" -m pytest -q tests/test_ta_complete.py tests/test_ta_event_graph.py tests/test_native_trace.py
```

下一步先凍結一個只讀當下已就緒 CX 端口與空 Z 鄰格的選擇規則，再測它能否在原生時鐘中直接避免上述衝突。禁止讀離線解或依來源編號硬寫，保留合法並行、原生無上限對照及完整電路成本。這 240 組只供開發，任何未見測試均須另按來源家族凍結。
