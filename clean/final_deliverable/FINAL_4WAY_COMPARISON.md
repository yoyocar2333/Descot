# 最終四方基準對決報告（`Pure2` vs. `MiniFlash` vs. `Ours-Compact [exp0]` vs. `Ours-Throughput [exp6]`）

> **公平性與範式說明**：`Pure2`（DASCOT 雙體基準）、`Ours-Compact (exp0)` 與 `Ours-Throughput (exp6)` 遵守**完全相同的物理硬體規則**（僅允許 `weight <= 2` 雙體量測、無 Twist、完整計入 `X/Z` 邊界旋轉）；`MiniFlash` 則為允許無限多體 Pauli 量測與 `T-hoisting` 的跨範式參考上限。

| 電路名稱 | `Pure2` (雙體基準)<br>`Grid` / Ticks / Rot / `V` / ms | `MiniFlash` (PBC上限)<br>`Grid` / Steps / `V` / ms | `Ours-Compact (exp0)`<br>`Grid` / Ticks / Rot / `V` / ms | `Ours-Throughput (exp6)`<br>`Grid` / Ticks / Rot / `V` / ms |
|---|---|---|---|---|
| `spec_36gates_q3` | `4x4` / 21t / r=0 / 336 / 5.9ms | `2x7` / 24t / 336 / 18.8ms | `4x4` / **22t** / r=0 / **352** / 38.5ms | `5x8` / **21t** / r=0 / 840 / 56.5ms |
| `bell_n4` | `4x4` / 12t / r=1 / 192 / 1.9ms | `4x4` / 6t / 96 / 13.9ms | `4x4` / **4t** / r=0 / **64** / 12.8ms | `5x8` / **4t** / r=0 / 160 / 21.3ms |
| `cat_state_n4` | `4x4` / 48t / r=0 / 768 / 7.6ms | `2x5` / 4t / 40 / 6.7ms | `4x4` / **3t** / r=0 / **48** / 2.7ms | `5x8` / **3t** / r=0 / 120 / 4.2ms |
| `hs4_n4` | `4x4` / 2t / r=0 / 32 / 0.3ms | `4x3` / 2t / 24 / 9.3ms | `4x4` / **2t** / r=0 / **32** / 8.0ms | `5x8` / **2t** / r=0 / 80 / 9.3ms |
| `qec_en_n5` | `7x4` / 13t / r=0 / 364 / 2.7ms | `2x7` / 11t / 154 / 26.7ms | `7x6` / **11t** / r=0 / **462** / 22.5ms | `7x8` / **11t** / r=0 / 616 / 21.9ms |
| `t_factory_bottleneck_n8` | `7x4` / 42t / r=2 / 1176 / 28.2ms | `5x7` / 27t / 945 / 453.1ms | `7x6` / **21t** / r=0 / **882** / 379.1ms | `7x8` / **19t** / r=0 / 1064 / 517.7ms |
| `parallel_t_n8` | `7x6` / 19t / r=0 / 798 / 20.3ms | `5x8` / 19t / 760 / 390.6ms | `7x6` / **18t** / r=0 / **756** / 440.0ms | `7x8` / **18t** / r=0 / 1008 / 354.2ms |
| `dense_cx_n12` | `7x7` / 45t / r=0 / 2205 / 133.9ms | `5x9` / 20t / 900 / 245.0ms | `7x9` / **17t** / r=2 / **1071** / 144.5ms | `7x11` / **12t** / r=0 / 924 / 138.9ms |
| `qft_n16` | `7x9` / 121t / r=0 / 7623 / 75.9ms | `5x12` / 107t / 6420 / 815.0ms | `7x9` / **119t** / r=0 / **7497** / 213.5ms | `7x11` / **121t** / r=0 / 9317 / 243.6ms |
| `mixed_dense_n16` | `7x7` / 53t / r=8 / 2597 / 60.5ms | `7x9` / 20t / 1260 / 437.3ms | `7x9` / **17t** / r=0 / **1071** / 114.5ms | `7x11` / **16t** / r=0 / 1232 / 308.7ms |
| `ghz_n20` | `10x9` / 9t / r=0 / 810 / 26.9ms | `8x9` / 9t / 648 / 216.0ms | `10x9` / **12t** / r=2 / **1080** / 90.9ms | `10x11` / **9t** / r=0 / 990 / 252.1ms |
| `dense_cx_n24` | `10x7` / 44t / r=6 / 3080 / 80.4ms | `8x10` / 15t / 1200 / 566.5ms | `10x9` / **14t** / r=0 / **1260** / 131.8ms | `10x11` / **12t** / r=0 / 1320 / 335.1ms |
| `adder_n28_clifford_t` | `10x10` / 77t / r=14 / 7700 / 309.0ms | `8x12` / 36t / 3456 / 3418.9ms | `13x9` / **44t** / r=2 / **5148** / 876.7ms | `13x11` / **30t** / r=0 / 4290 / 1043.9ms |
| `random_clifford_t_n32` | `13x9` / 59t / r=0 / 6903 / 346.3ms | `10x12` / 40t / 4800 / 2339.9ms | `13x9` / **51t** / r=9 / **5967** / 1087.4ms | `13x11` / **41t** / r=2 / 5863 / 1446.8ms |

## 核心量化對比摘要（14 個基準電路）
- **同規則架構增益（vs. `Pure2`）**：
  - `Ours-Compact (exp0)`：平均 `Ticks` 縮減 **32.1%**、平均 `Space-Time Volume` 縮減 **24.5%**、總旋轉次數由 `31` 次降至 `15` 次（**-51.6%**）。
  - `Ours-Throughput (exp6)`：平均 `Ticks` 縮減 **38.8%**、平均 `Space-Time Volume` 縮減 **-7.3%**、總旋轉次數由 `31` 次降至 **`2` 次**（**-93.5%**，13/14 電路達成 `Rot = 0`）。
- **跨範式對決（vs. `MiniFlash`）**：
  - `Ours-Throughput (exp6)` 在 **12/14** 個電路中於執行步數（`Ticks <= MF Steps`）追平或擊敗多體 `MiniFlash`（包含 `adder_n28`: `30t` vs `36t`、`dense_cx_n12`: `12t` vs `20t`、`t_factory_bottleneck_n8`: `19t` vs `27t`）。
  - `Ours-Compact (exp0)` 在 **4/14** 個電路中達成更優或打平的 `Space-Time Volume`（如 `bell_n4`: `64` vs `96`、`t_factory_bottleneck_n8`: `882` vs `945`、`parallel_t_n8`: `756` vs `760`、`mixed_dense_n16`: `1071` vs `1260`）。

## 純硬體佔用格數（Physical Tiles）與旋轉次數（Rotations）摘要
- **物理面積緊湊度（Physical Grid Footprint）**：`Ours-Compact (exp0)` 在嚴格雙體架構下將硬體面積大幅壓低，於多數電路貼近多體 `MiniFlash`（例如 `bell_n4`: `16 = 16`、`mixed_dense_n16`: `63 = 63`），在最高規模 `random_clifford_t_n32` 甚至以 **`117 tiles`（`13×9`）勝過 `MiniFlash` 的 `120 tiles`（`10×12`）**。
- **旋轉消除效能**：在相同雙體物理規則下，總旋轉次數由 `Pure2` 的 `31` 次降至 `Ours-Compact (exp0)` 的 `15` 次（**-51.6%**），並於 `Ours-Throughput (exp6)` 進一步降至 **`2` 次**（**-93.5%**，13/14 電路 `Rot = 0`）。
