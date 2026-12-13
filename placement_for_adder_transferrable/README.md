```text
# use the following to reproduce
placement_for_adder_transferrable/
├── preprocessor.py & scheduler.py
├── adder_n28_clifford_t.qasm
└── placements/
    ├── verify_2x2_noRotate_alter01aligned.py [最優 45t]
    ├── verify_6x5_noRotate.py               [稀疏 46t]
    ├── verify_2x1_noRotate.py               [伸縮 46t]
    └── verify_2x2_rotatable_48t             [可旋 48t]

# use the following to see the results
verify_output/
└── 2x1_noRotate/
    ├── 12figs  <----------------------------FIGURES HERE!!!!
    ├── pair_2x1_elastic_scheduler.py   <--clean src code!!
    ├── ....zip
├── 2x2_noRotate...
├── 2x2_rotatable_M2...
└── 6x5_noRotate...

# kissat related
[載入佈局] 使用內建 2x2 交錯最優座標 (28/32 slots)
=== [Kissat 實體路由真下界認證 | 2x2 零旋轉靜態構造] ===
  - 零走廊 0-Ancilla CX 數量: 21 道 (路徑變數=0)
  - 全電路預枚舉合法簡單路徑總數: 1510 條

  [二分搜尋] T = 40t -> UNSAT          | vars=218671, clauses= 655797 |  2.67s
  [二分搜尋] T = 43t -> SAT            | vars=285004, clauses= 861104 | 19.61s
  [二分搜尋] T = 41t -> UNSAT          | vars=240847, clauses= 723984 |  7.06s
  [二分搜尋] T = 42t -> UNSAT          | vars=262913, clauses= 792393 | 14.63s

=== [完整 T = 35t ~ 45t 實體路由精確下界總表] ===
  T = 35t | UNSAT          | vars=108003, clauses= 319987 |  0.30s
  T = 36t | UNSAT          | vars=129967, clauses= 386133 |  0.59s
  T = 37t | UNSAT          | vars=151925, clauses= 452806 |  0.66s
  T = 38t | UNSAT          | vars=173893, clauses= 520040 |  0.78s
  T = 39t | UNSAT          | vars=196540, clauses= 587925 |  1.75s
  T = 40t | UNSAT          | vars=218671, clauses= 655797 |  2.67s
  T = 41t | UNSAT          | vars=240847, clauses= 723984 |  7.06s
  T = 42t | UNSAT          | vars=262913, clauses= 792393 | 14.63s
  T = 43t | SAT            | vars=285004, clauses= 861104 | 19.61s  <-- 實體路由真正下界 T*
  T = 44t | SAT            | vars=307074, clauses= 930091 | 23.44s
  T = 45t | SAT            | vars=329117, clauses= 999352 | 27.87s
[2/4] 正在驗證 T=42t (UNSAT) 並提取 T=43t (SAT) 精確實體路徑...
  - T = 42t -> UNSAT (耗時 15.62s)
  - T = 43t -> SAT (耗時 19.76s)
[3/4] 8 項物理硬約束逐拍稽核通過：0 違規 PASS！(總拍數 = 43t)
```
