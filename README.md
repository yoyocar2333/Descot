# DASCOT 原生擴充研究

**從原作者程式出發，讓排程、X/Z 邊界與編碼執行時間能被逐項核對。**

研究問題：固定 layout、可用資源與編譯預算後，納入有 backend 依據的 patch 操作時間，能否降低完整電路的容錯執行 makespan？

| 先看什麼 | 入口 |
|---|---|
| 原作者沿用哪些？我們改在哪個函式？ | [原碼差異與程式導覽](docs/README.md) |
| 已完成哪些成果？圖與原始數據在哪裡？ | [精選結果與完整證據](docs/RESULTS.md) |
| 要執行或繼續修改程式 | [完整研究分支](https://github.com/yoyocar2333/Descot/tree/research/2026-11-16-problem-driven) · [執行方式](docs/README.md#執行方式) |

## 改動重點

- **原生 DASCOT 是主幹**：保留 routing driver、enumeration／SA、mapping 介面及 Dijkstra path primitive。
- **直接原碼修改很小**：兩個既有 patch 合計 30 行新增／2 行刪除，僅改 `sim_anneal_route` 與 `route_gate`，加入可選 trace／front state 與方向端口。
- **完整來源接到實際事件**：在受限支援域保留原 gates、量測與 dependencies，綁定原生 XY paths、完整 footprint／lifetime、編碼時間與輸出驗證。

[Trace patch](patches/wisq-native-trace-v1.patch) · [X/Z state patch](patches/wisq-native-port-state-v1.patch) · [原作者 wisq（固定 revision）](https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca)

## 已有成果

| 證據 | 實測結果 | 範圍 |
|---|---|---|
| 原 Phase 1 two-step 搜尋 | 相對 one-step，中位 routed depth −3.69%；16 勝／8 平／0 負 | 24 組 synthetic held-out 配對、原 SCMR 抽象／每決策工作預算 |
| 原生基準重現 | 原碼／trace 關閉／trace 開啟，各 84 份完整 schedule hashes 相符 | 確認 observer 沒有改變原排程 |
| 完整 graph-state 幾何 | ancilla 路徑面數總和 60→44（−26.67%） | 三控制皆 699 Stim TICK／700 emitted moments，達到當前固定 profile 下界 |

上述為既有凍結結果；方法、時間成本、完整勝平負及支援邊界見[結果總覽](docs/RESULTS.md)。One48／Two48 與直接修改原生 reward 的 Author＋Two 分開列示。資源／routing 成果不換算成完整 decoded-error 改善。

## 完整編碼事件時間軸

![完整 graph-state 的三個原生候選時間軸](figures/native_graphstate_timeline_2026-12-07.svg)

[查看對應路徑幾何](figures/native_graphstate_geometry_2026-12-07.svg) · [來源、方法、hash 與重播](https://github.com/yoyocar2333/Descot/blob/917ff3d0662304f9e85c3a0036780456f909344d/docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md)

---

這是 **`showcase/clean` 展示分支**。頂層只保留導覽、兩個 patch 與既有成果圖；完整程式、原始資料、歷史研究及已交簡報在研究分支保留。本封面對齊研究快照 [917ff3d](https://github.com/yoyocar2333/Descot/commit/917ff3d0662304f9e85c3a0036780456f909344d)。

本次整理 **0 new shots**，沒有重跑實驗；μ 維持 0。下一步以原生 DASCOT 為基底，選擇具有不同合法完整 makespan 的公開來源，再凍結資源與搜尋／CPU 預算比較。
