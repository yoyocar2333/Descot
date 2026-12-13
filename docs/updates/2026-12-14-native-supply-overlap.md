# 12/14　讓已確定的 T 需求提前進入工廠

[一頁看程式、時間圖及重播](../../results/native_supply_overlap_2026-12-14/README_ZH.md) · [事前凍結](https://github.com/yoyocar2333/Descot/commit/0447ce9c85ec2ace18f8ee3f8f03dc5036131a0b) · [完整數字](../../results/native_supply_overlap_2026-12-14/summary.json)

| 完整 Simon n6，9×9 固定版圖 | TA time step | compile time 中位數 |
|---|---:|---:|
| 原生 criticality，前驅完成才製備 | 138 | 31.441 ms |
| 同一評分，前驅 CNOT 啟動後就製備 | 122 | 29.652 ms |

沿用 wisq 接點與全部路徑。14 次製備各占 10 步，兩組尖峰同為 3 座工廠。一條最長路徑含 8 次觸發，合計少等 16 步。雙向交換供應觸發延遲後，兩邊都精確對上對方 126 個事件的起點。完整 6 輸出與資源重播通過，相關測試 45 項通過。

只計一個開發來源，勝／平／負為 1／0／0。每組三次、每次 1 CPU 秒接受上限，無編譯加速推論。假設工廠獨立、校正即時，physical T 及跨來源效果待驗證。先在其他完整已見來源檢驗適用範圍和工廠競爭，維持未見家族隔離。0 new shots，μ = 0。
