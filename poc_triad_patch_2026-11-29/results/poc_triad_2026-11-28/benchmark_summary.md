# 獨立幾何 Adapter POC 補充實驗

- 固定 seed：`1`；spacing：`3`；Top-K：`8`；每案重複：`10` 次。
- 此為隔離 POC 結果，不屬於、亦不更改凍結簡報的 One48 / Two48 / Author + Two 數據。
- 排程時間排除 oracle 子程序啟動與編譯；Hamada C++ 內部 kernel 時間另列。Python+IPC 時間為 scheduler wall time 減去 C++ kernel 內部計時。
- protected idle 是 H/CX=3 block-z 的邏輯 data-patch profile，不是實體編譯量。`dynamic_route_calls` 包含當前候選及下一 front rollout 的所有 Hamada 路徑查詢；`turned detours` 是實際選用、XY 至少轉向一次的路徑數。

## 實測比較

| 電路 | gates | CX | T+Tdg | collision fronts | dynamic calls | turned detours | Fixed steps | Gated steps | Δ steps | Fixed idle (block-z) | Gated idle (block-z) | Δ idle | Fixed ms | Gated ms | Hamada kernel ms | Python+IPC ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cat_state_n4 | 8 | 3 | 0 | 0 | 0 | 0 | 3 | 3 | +0 | 27 | 27 | +0 | 0.4483 | 0.3153 | 0.0000 | 0.3153 |
| hs4_n4 | 32 | 4 | 0 | 0 | 0 | 0 | 2 | 2 | +0 | 24 | 24 | +0 | 1.4291 | 0.6451 | 0.0000 | 0.6451 |
| bell_n6 | 13 | 3 | 0 | 0 | 0 | 0 | 1 | 1 | +0 | 9 | 9 | +0 | 0.7383 | 0.2289 | 0.0000 | 0.2289 |
| bell_n4 | 9 | 2 | 0 | 0 | 0 | 0 | 1 | 1 | +0 | 6 | 6 | +0 | 0.2963 | 0.1740 | 0.0000 | 0.1740 |
| grover_n2 | 18 | 2 | 0 | 0 | 0 | 0 | 2 | 2 | +0 | 12 | 12 | +0 | 0.8516 | 0.3998 | 0.0000 | 0.3998 |
| linear_seed01 | 15 | 5 | 0 | 0 | 0 | 0 | 4 | 4 | +0 | 18 | 18 | +0 | 1.2026 | 0.4437 | 0.0000 | 0.4437 |
| synthetic_collision_seed_41001 | 7 | 2 | 3 | 1 | 4 | 2 | 2 | 1 | -1 | 18 | 3 | -15 | 0.3928 | 2.4932 | 0.1663 | 2.3110 |
| synthetic_collision_seed_41002 | 7 | 2 | 3 | 1 | 4 | 2 | 2 | 1 | -1 | 18 | 3 | -15 | 0.4911 | 2.4751 | 0.2641 | 2.1012 |
| synthetic_collision_seed_41003 | 7 | 2 | 3 | 1 | 4 | 2 | 2 | 1 | -1 | 18 | 3 | -15 | 0.5220 | 2.5601 | 0.3604 | 2.1966 |
| synthetic_collision_seed_41004 | 7 | 2 | 3 | 1 | 4 | 2 | 2 | 1 | -1 | 18 | 3 | -15 | 0.5525 | 2.4248 | 0.2671 | 2.1475 |
| synthetic_collision_seed_41005 | 7 | 2 | 3 | 1 | 4 | 2 | 2 | 1 | -1 | 18 | 3 | -15 | 0.4750 | 2.0812 | 0.1527 | 1.9143 |

## 掃描與相容性

- 掃描 `.qasm`：17 個；固定 POC 模型可排程：11 個；掃描到既有碰撞案例：0 個。
- 固定 seed 合成補充：5 個；完整碰撞案例：5 個。
- 幾何檢查是明確 2D abstract geometric/turn adapter：投影後四連通且不重複頂點、避開其他活體 patch 與已保留路徑、檢查 Hamada XY 整數格的 checkerboard bipartite parity，並記錄 XY 轉角數。XY→CircLS coarse-cell 只是假設 identity scale、未校準；這不是 CircLS 原生 boundary/X-Z orientation 規則，也不證明 Hamada CNOT 與 joint-Pauli 物理語義等價。
- 已支援並保留 `t`, `tdg`, `s`, `sdg` 操作；此 POC 將它們建模為零 routing-time 的單量子位元操作，沒有執行完整物理編譯。

## 重播資料

- 每個 source path、SHA-256、逐 front 決策、候選 R1/R2、動態路徑與 timing 元件均記錄在本 JSON 的 `circuits` 與 `scan` 欄位。
- 預先已存在的 Hamada binary：`existing_binary`；編譯／程序啟動時間不計入 scheduler-only timing。
