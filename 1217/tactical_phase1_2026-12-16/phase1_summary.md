# Phase 1 實驗全組合對照表（Circuit A–E + `simon_n6` 9 宮格／XZ 初始化排列）

## 1. Circuit A–D 微單元測試對照表

| Circuit | Feature Set | Scheduler | Status | Ticks | Total Vol | Peak WS | Search Nodes |
|---|---|---|---|---:|---:|---:|---:|
| Circuit_A_Rot_CNOT | Static_Base | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_A_Rot_CNOT | Static_Base | Mode1_OneStep | PASS | 2 | 16 | 3 | 2 |
| Circuit_A_Rot_CNOT | Static_Base | Mode2_TwoStep | PASS | 2 | 16 | 3 | 3 |
| Circuit_A_Rot_CNOT | Static_Base | Mode3_TwoTick | PASS | 2 | 16 | 3 | 3 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot | Mode1_OneStep | FAIL_TIMEOUT | 40 | - | - | 81 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot | Mode2_TwoStep | PASS | 2 | 16 | 3 | 13 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot | Mode3_TwoTick | PASS | 2 | 16 | 3 | 13 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot_FreeMove | Mode1_OneStep | PASS | 1 | 24 | 2 | 96 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 1 | 24 | 2 | 1049 |
| Circuit_A_Rot_CNOT | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 1 | 24 | 2 | 1049 |
| Circuit_B_CNOT_CNOT | Static_Base | Mode0_Greedy | PASS | 2 | 16 | 2 | 3 |
| Circuit_B_CNOT_CNOT | Static_Base | Mode1_OneStep | PASS | 4 | 24 | 1 | 8 |
| Circuit_B_CNOT_CNOT | Static_Base | Mode2_TwoStep | PASS | 2 | 16 | 2 | 19 |
| Circuit_B_CNOT_CNOT | Static_Base | Mode3_TwoTick | PASS | 2 | 16 | 2 | 17 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 2 | 16 | 2 | 3 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot | Mode1_OneStep | FAIL_TIMEOUT | 40 | - | - | 91 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot | Mode2_TwoStep | PASS | 2 | 16 | 2 | 99 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot | Mode3_TwoTick | PASS | 2 | 16 | 2 | 73 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 2 | 16 | 2 | 3 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot_FreeMove | Mode1_OneStep | PASS | 4 | 82 | 2 | 324 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 2 | 38 | 3 | 2973 |
| Circuit_B_CNOT_CNOT | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 2 | 38 | 3 | 2259 |
| Circuit_C_Rot_Move_CNOT | Static_Base | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_C_Rot_Move_CNOT | Static_Base | Mode1_OneStep | PASS | 2 | 16 | 3 | 2 |
| Circuit_C_Rot_Move_CNOT | Static_Base | Mode2_TwoStep | PASS | 2 | 16 | 3 | 3 |
| Circuit_C_Rot_Move_CNOT | Static_Base | Mode3_TwoTick | PASS | 2 | 16 | 3 | 3 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot | Mode1_OneStep | FAIL_TIMEOUT | 40 | - | - | 81 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot | Mode2_TwoStep | PASS | 2 | 16 | 3 | 13 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot | Mode3_TwoTick | PASS | 2 | 16 | 3 | 13 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 2 | 16 | 3 | 2 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot_FreeMove | Mode1_OneStep | PASS | 1 | 24 | 2 | 96 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 1 | 24 | 2 | 1071 |
| Circuit_C_Rot_Move_CNOT | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 1 | 24 | 2 | 1071 |
| Circuit_D_CNOT_Move | Static_Base | Mode0_Greedy | PASS | 4 | 28 | 3 | 4 |
| Circuit_D_CNOT_Move | Static_Base | Mode1_OneStep | PASS | 4 | 28 | 3 | 4 |
| Circuit_D_CNOT_Move | Static_Base | Mode2_TwoStep | PASS | 4 | 28 | 3 | 8 |
| Circuit_D_CNOT_Move | Static_Base | Mode3_TwoTick | PASS | 4 | 28 | 3 | 8 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 4 | 28 | 3 | 4 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot | Mode1_OneStep | FAIL_TIMEOUT | 40 | - | - | 81 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 40 | - | - | 365 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 40 | - | - | 365 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 4 | 28 | 3 | 4 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot_FreeMove | Mode1_OneStep | PASS | 4 | 76 | 5 | 185 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 4 | 76 | 5 | 2089 |
| Circuit_D_CNOT_Move | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 4 | 76 | 5 | 2089 |

## 2. Circuit E (`simon_n6`) 9 宮格 Placement × X/Z 初始化排列對照表

| Placement | XZ Init | Feature Set | Scheduler | Status | Ticks | Total Vol | V_op / V_ws / V_rt / V_wait | Peak WS |
|---|---|---|---|---|---:|---:|---|---:|
| Image_Exact_Placement | Image_XZ_Mixed | Static_Base | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Image_XZ_Mixed | Static_Base | Mode2_TwoStep | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Image_XZ_Mixed | Static_Base | Mode3_TwoTick | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 27 | 744 | 54/165/417/108 | 11 |
| Image_Exact_Placement | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 27 | 744 | 54/165/417/108 | 11 |
| Image_Exact_Placement | Uniform_H | Static_Base | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_H | Static_Base | Mode2_TwoStep | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_H | Static_Base | Mode3_TwoTick | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 27 | 744 | 54/165/417/108 | 11 |
| Image_Exact_Placement | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 27 | 744 | 54/165/417/108 | 11 |
| Image_Exact_Placement | Uniform_V | Static_Base | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_V | Static_Base | Mode2_TwoStep | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_V | Static_Base | Mode3_TwoTick | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Image_Exact_Placement | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Image_Exact_Placement | Alternating_HV | Static_Base | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Alternating_HV | Static_Base | Mode2_TwoStep | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Alternating_HV | Static_Base | Mode3_TwoTick | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Image_Exact_Placement | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Image_Exact_Placement | EdgeAware_Simon | Static_Base | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | EdgeAware_Simon | Static_Base | Mode2_TwoStep | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | EdgeAware_Simon | Static_Base | Mode3_TwoTick | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 440 | 56/136/136/112 | 7 |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Image_Exact_Placement | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 752 | 56/166/418/112 | 9 |
| Compact_2x3_Cluster | Image_XZ_Mixed | Static_Base | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Image_XZ_Mixed | Static_Base | Mode2_TwoStep | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Image_XZ_Mixed | Static_Base | Mode3_TwoTick | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 26 | 604 | 52/98/350/104 | 5 |
| Compact_2x3_Cluster | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 26 | 604 | 52/98/350/104 | 5 |
| Compact_2x3_Cluster | Uniform_H | Static_Base | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_H | Static_Base | Mode2_TwoStep | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_H | Static_Base | Mode3_TwoTick | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 26 | 604 | 52/98/350/104 | 5 |
| Compact_2x3_Cluster | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 26 | 604 | 52/98/350/104 | 5 |
| Compact_2x3_Cluster | Uniform_V | Static_Base | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_V | Static_Base | Mode2_TwoStep | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_V | Static_Base | Mode3_TwoTick | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 328 | 56/80/80/112 | 3 |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 27 | 614 | 54/100/352/108 | 5 |
| Compact_2x3_Cluster | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 27 | 614 | 54/100/352/108 | 5 |
| Compact_2x3_Cluster | Alternating_HV | Static_Base | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | Alternating_HV | Static_Base | Mode2_TwoStep | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | Alternating_HV | Static_Base | Mode3_TwoTick | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 616 | 56/98/350/112 | 5 |
| Compact_2x3_Cluster | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 616 | 56/98/350/112 | 5 |
| Compact_2x3_Cluster | EdgeAware_Simon | Static_Base | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | EdgeAware_Simon | Static_Base | Mode2_TwoStep | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | EdgeAware_Simon | Static_Base | Mode3_TwoTick | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 304 | 56/68/68/112 | 3 |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 26 | 580 | 52/86/338/104 | 5 |
| Compact_2x3_Cluster | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 26 | 580 | 52/86/338/104 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | Static_Base | Mode0_Greedy | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | Static_Base | Mode2_TwoStep | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | Static_Base | Mode3_TwoTick | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 24 | 336 | 48/96/96/96 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 24 | 336 | 48/96/96/96 | 5 |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 640 | 56/110/362/112 | 6 |
| Diagonal_Spread | Image_XZ_Mixed | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 640 | 56/110/362/112 | 6 |
| Diagonal_Spread | Uniform_H | Static_Base | Mode0_Greedy | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_H | Static_Base | Mode2_TwoStep | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_H | Static_Base | Mode3_TwoTick | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 24 | 328 | 48/92/92/96 | 5 |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 24 | 328 | 48/92/92/96 | 5 |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 640 | 56/110/362/112 | 6 |
| Diagonal_Spread | Uniform_H | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 640 | 56/110/362/112 | 6 |
| Diagonal_Spread | Uniform_V | Static_Base | Mode0_Greedy | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_V | Static_Base | Mode2_TwoStep | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_V | Static_Base | Mode3_TwoTick | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 24 | 328 | 48/92/92/96 | 5 |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 24 | 328 | 48/92/92/96 | 5 |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 664 | 56/122/374/112 | 6 |
| Diagonal_Spread | Uniform_V | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 664 | 56/122/374/112 | 6 |
| Diagonal_Spread | Alternating_HV | Static_Base | Mode0_Greedy | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Alternating_HV | Static_Base | Mode2_TwoStep | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Alternating_HV | Static_Base | Mode3_TwoTick | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 28 | 376 | 56/104/104/112 | 5 |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 656 | 56/118/370/112 | 6 |
| Diagonal_Spread | Alternating_HV | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 656 | 56/118/370/112 | 6 |
| Diagonal_Spread | EdgeAware_Simon | Static_Base | Mode0_Greedy | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | EdgeAware_Simon | Static_Base | Mode2_TwoStep | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | EdgeAware_Simon | Static_Base | Mode3_TwoTick | PASS | 28 | 384 | 56/108/108/112 | 5 |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot | Mode0_Greedy | PASS | 24 | 336 | 48/96/96/96 | 5 |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot | Mode2_TwoStep | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot | Mode3_TwoTick | FAIL_TIMEOUT | 80 | - | - | - |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode0_Greedy | PASS | 24 | 336 | 48/96/96/96 | 5 |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode2_TwoStep | PASS | 28 | 672 | 56/126/378/112 | 6 |
| Diagonal_Spread | EdgeAware_Simon | 1T_CX_2T_Rot_FreeMove | Mode3_TwoTick | PASS | 28 | 672 | 56/126/378/112 | 6 |
