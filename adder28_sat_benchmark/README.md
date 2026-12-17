# adder_n28 SAT Lower-Bound & Schedule Verification Toolkit

對比 **實驗組 B（`8/25` 十字島構型，`10×10 = 100` tiles）** 與 **對照組 A（等面積 `17×6 = 102` tiles 四象限走廊）** 在 `adder_n28_clifford_t.qasm`（28 qubits, 243 行：`112 CX + 98 T + 33 H`）上的 SAT（Kissat）理論下界與硬約束稽核工具。

## 重要更新
1. **對照組 A 重構為 `17×6` 四象限構型（102 tiles，密度 ≈ 0.275）**：每象限 7 顆 Data Qubit（4×7=28），中央預留 2-wide 主走道（`c=2,3`）與橫向走道（`r=8`），四角與長邊中點支援 4 座或 6 座 T 工廠（`--factory-count 4|6`）。
2. **嚴格物理硬約束**：
   - 全操作逐拍逐格 tile-disjoint（`1-tick 2×2 CNOT`、`2-tick 1×1 CNOT`、`T` 進廠路徑、`2-tick` 旋轉）。
   - `T` 閘預設 `--factory-mode ports --tp 1`（per-port 互斥與冷卻鎖）。
   - `H` 閘執行時同步翻轉朝向（`ori 0 ↔ 1`）。
3. **高效剪枝與搜尋**：ASAP + ALAP（`rem_ticks`）雙向時間窗剪枝、`--search binary` 二分搜尋、`rows+cols` 動態路徑上限與 `(長度, 轉彎)` 排序。

## 快速指令
```bash
# 本地 WSL2 煙霧測試（12 gates，含 CX / H / T，預設 ports + binary）
python3 run_experiment.py --kissat ~/kissat/build/kissat --smoke --t-min 1 --t-max 16

# 完整 Phase A 掃描（建議於 Colab 執行）
python3 run_experiment.py --kissat ./kissat/build/kissat --layout both --phase A --factory-mode ports --factory-count 6 --tp 1 --search binary --timeout 300
```
