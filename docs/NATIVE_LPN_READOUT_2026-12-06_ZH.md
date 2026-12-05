# 完整公開 LPN：原生路徑、五位元隨機讀出與容錯時間軸

日期：2026-12-06（Asia/Taipei）。依 11/30 報告後方向，本輪解除「只接受確定輸出／正向 CX」的實質支援缺口：完整 QASMBench `lpn_n5` 經原生 DASCOT 路徑，編譯成有完整 data／ancilla lifetime 的理想編碼電路，並驗證全部五個原始輸出的聯合分布。沒有再增加 hs4 movement 變體。

## 新增能力與採納判定

採納 [native_random_readout.py](../native_random_readout.py) 的受限完整來源／讀出資格介面及 [run_native_lpn.py](../run_native_lpn.py) 的事前凍結與重播入口。來源的 9 H、2 CX、5 measurements 共 **16 操作、5 原輸出全部保留**；逆向 `CX(3,2)` 使用既有原生方向端點與 actual-XY lowering，沒有換成 `CX(2,3)`。q1／q4 雖不在 CX stream，仍各執行兩個原始 H，並存活到共同終端讀出，沒有取消 H 或刪除 spectator qubits。

這完成一份完整公開來源的 backend／讀出資格增量。LPN 的兩個 CX 都以 q2 為 target，原生 fronts 是 singleton，**不適合作為排程勝負來源**；因此不接著在這份來源調 reward、weights、seeds 或 L-turn。下一門檻仍是有真競爭的完整公開來源、必要 gate 支援、家族隔離及公平預算，不把這次支援成功改稱 scheduler 收益。

## 固定來源、原生基準與家族

| 項目 | 固定值／實測證據 |
|---|---|
| 公開來源 | [pnnl/QASMBench small/lpn_n5/lpn_n5.qasm](https://github.com/pnnl/QASMBench/blob/357b942396d5c2b7cbc1c229c585a6ef5ccaebac/small/lpn_n5/lpn_n5.qasm) |
| source revision | `357b942396d5c2b7cbc1c229c585a6ef5ccaebac` |
| source Git blob | `a7f51693c0d8f764c87bb2def255f85be0c6cabf` |
| source SHA-256 | `4216e9b4fdf9f22e6ae4f92a67aac8c634209093db4e3f0290f5413165b4de87` |
| 原檔／license | [未改寫來源與 NOTICE](../benchmarks/public_2026-12-06/qasmbench/NOTICE)、[manifest](../benchmarks/public_2026-12-06/manifest.json) |
| wisq revision | `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca` |
| 隔離 working copy | `../external/wisq-lpn-2026-12-06`；沿用 observer 與 optional port-state 小 patch，本輪沒有新增 native 搜尋改動 |
| TQEC revision | `50fa2210597632a79bd266b56a5fb8d9b00747bb` |
| 執行環境 | Python 3.12.16、[59 項固定依賴](../requirements-lock.txt)、Stim 1.16.0 |
| default unit-time control | `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` 完全重現 |
| LPN native schedule | `1291c7ff48a29fbad452f71d843910dc208a7a55ece2e98916afa773fa1fba29` |

固定 seed1、原 enumeration／SA、criticality、Dijkstra、原 mapping 與 path primitives；兩個 front 各 ready1／routed1／order1，無 cap、無串行 fallback、無候選移除。完整 source DAG 及 source IDs 留在 raw，native CX projection 不冒充完整來源。

固定 data block XY 為 `(0,0),(3,3),(6,6),(9,9),(12,12)`，對應宣告的 14×14 原生 board；此 board 由固定 mapping 包絡導出，是本次模型資源，不聲稱實際晶片容量。完整中間 footprints／sites／data worldlines／ancilla graph 與所有編譯 slices 保留。本來源無 T、magic-state 或 feedback；沒有為支援而刪去它們。其他含 T／feedback 來源保留拒絕分母。

LPN 已在 12/05 intake 看過，固定為 development。它的小型實例形成 GHZ-like 相關輸出，不能當作 Bell／GHZ 之外的獨立 held-out 證據。[家族紀錄](../benchmarks/POST_REPORT_FAMILY_SPLIT_2026-12-06_NATIVE.json) 保留既有 reserved Qiskit policy hash，未開封／未取樣。[active native profile 支援表](../benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-06.json) 保留原七來源再加 LPN：2/8 有完整原生 ideal/readout 資格（hs4 舊證據＋LPN 本輪），3/8 frontend admitted，另外五份保留拒絕原因；frontend admission 不等於 physical 通過。歷史其他 adapter 的分母與結果不改寫。

## 原始隨機輸出如何完整驗證

原始 `zzzzz` 情況只有 rank4 的確定性 correlation constraints，卻有 **5 個原始 classical output bits**。新增介面保留全部五個 final-data parity rows，使用 compiler correlations 的固定 GF(2) right inverse 補上 measurement byproduct parity，保留 original Pauli-frame offsets 與 classical-bit ordering。若 raw final rows 為 B、compiler output correlation matrix 為 F、對應 record rows 為 O，固定 C 滿足 FC=I，使用 `Y = B + C(O + FB)`（mod2）；C 由 compiler basis 決定，沒有用 source 機率擬合。所有五個 final logical-X probes 必須獨立對應五個輸出，不能省略隨機位元。

對完整 physical circuit 的 Stim stabilizer flows 做含 input-Pauli transpose／phase 的精確消去，得到全部 affine measurement relations。只在分析副本移除 DETECTOR／OBSERVABLE annotations，不移除 physical gates／measurements。比較全部 32 signed-Z inputs × 32 Walsh characters，共 **1,024 項精確等式**，再重建完整聯合分布；沒有 sampler、noise 或 DEM。

原始零輸入的結果（bit 順序 **`[c0,c1,c2,c3,c4]`**）：

| 原始輸出 | 精確機率 |
|---|---:|
| `[0,0,0,0,0]` | 1/2 |
| `[1,0,1,1,0]` | 1/2 |

這是一個 intrinsic random bit，不是 50% error。physical flow certificate 包含 3,671 flow generators、quantum elimination rank659、measurement relation rank3012。上述是完整 ideal 聯合分布資格；沒有為 intrinsically random outputs 定義／驗證完整 decoded-circuit any-error。rank4 correlation observables 不能直接當成完整五輸出的 error basis。

## 完整 source channel、故障範圍與時間

為覆蓋全部 10 個 source X/Z generators，事前固定七個互異 input/output boundary pairs；只有 `original_z` 保持原應用的 preparation／readout，其他六份是完整 unitary 的 channel characterization，不是七個應用或七種排程。各案完整 source unitary、source X-frame、signed physical baseline flows、input/output probes 皆通過。baseline signed-flow check 使用 Stim 的 2^-256 per-call false-accept bound；其餘 GF(2) probe／分布檢查為確定性運算。

| case | input → output bases | 檢查的 source generators | 確定 correlation rank | 宣告 fault-set 距離 |
|---|---|---|---:|---:|
| original_z | zzzzz → zzzzz | Z0,Z1,Z3,Z4 | 4 | 3 |
| basis_01 | zzzzz → xzxxz | Z2 | 3 | 3 |
| basis_02 | xzzzz → xzzzz | X0 | 4 | 3 |
| basis_03 | zxzzz → zxzzz | X1 | 4 | 3 |
| basis_04 | zzxzz → zzzzz | X2 | 5 | 3 |
| basis_05 | zzzxz → zzzxz | X3 | 4 | 3 |
| basis_06 | zzzzx → zzzzx | X4 | 4 | 3 |

每案枚舉 **890,733 個**既有固定 local-Pauli fault channels，排除全部 weight1/2 undetected flips 並重播 weight3 witnesses。距離只針對各案宣告的 deterministic correlation basis 與 fault support，不是完整五輸出的 decoded-any-error，亦不外推為通用任意輸入容錯定理。未新增 DEM／噪聲成本模型。

七案同一 gate graph；其量尺分開如下。

| 量尺 | 本輪值 | 定義／界線 |
|---|---:|---|
| SCMR routing time steps | 2 | 原生 CX groups |
| source H layers／logical-H pipes | 4／9 | 所有 source H 實際保留 |
| template blocks-z | 18 | 固定 TQEC 圖的時間軸範圍 |
| Stim TICK／emitted moments | 426／427 | 實際輸出 circuit；最後 measurement 在 moment426 |
| LS τ／QEC rounds／ns | null／null／null | 未驗證換算 |
| physical site catalogue union | 575 | 全時間座標聯集，非 board capacity 或硬體節省 |
| data patch·moments | 2,135 | 五條 data worldlines 全程存活 |
| protected-idle patch·moments | 1,148 | 同來源事件定義，保留完整等待 |
| terminal classical wall latency | null | 保留所有 parity-record dependencies，未假設 0ns |

![由 raw 產生的完整 source 時間軸](../figures/native_lpn_2026-12-06.svg)

完整事件順序：H(q0,q1,q3,q4)0–70；H(q1,q4)70–140；source CX4(q3→q2)140–203；H(q3)203–273；CX5(q0→q2)273–336；H(q0,q2)336–406；五個 readouts406–427。source H 的 physical X/Z orientation 交換逐條保留，CNOT bends 不當成 data-patch rotations。本輪無 movement／identity rotation 事件；未執行欄位沿用 null。[讀出 dependency ledger](../results/native_lpn_2026-12-06/readout_availability.json) 記錄所有 source output 使用的 physical measurement indices、frame offset 及 record availability（皆 after moment427）。427 是 quantum emitted makespan，不包含尚未校準的 terminal classical processing／device-return wall latency。

## 凍結、實際執行與獨立計時

[protocol](../results/native_lpn_2026-12-06/protocol.json) 在 routing 前固定程式／model／source／layout／seed／七個 bases／全部輸出 character masks／fault support／停止規則；raw `compile_freeze.json` 在七次 physical compile 前固定 selected plan、raw routes、各 graph／external flows。任何 source／path／phase／distribution／distance 缺漏即停止，不以換 seed／geometry 救結果。

| 執行類別 | 實際數量 |
|---|---:|
| 研究 native routing | 2（default hs4 hash control1＋完整 LPN1） |
| 新 ideal physical compilations | 7 |
| 研究 generator/phase／structural scans | 7／7 |
| 完整原應用 joint-distribution check | 1（1,024 characters） |
| 獨立 compile-free replay | 七案全通過；另7 phase／7 scans／1 distribution |
| 舊 hs4 immutable ideal 的讀出向後檢查 | 1，256 characters，0新 route／compile |
| 軟體回歸 | **385 passed**，279.74秒 |
| 研究新 shots／noisy／DEM／MC／decode | **0／0／0／0／0** |

軟體 fixture sampler 分帳：549 sample calls、17,812 p=0 或確定性樣本、0 stochastic-noise samples；不冒充新研究 shots。獨立 replay elapsed213.199秒，與 software suite 同時執行，不當成公平 CPU benchmark。

原生 LPN routing wall0.000294秒，其中 front-state0.000066秒、scorer inclusive0（兩次 singleton 分支未呼叫 reward）；default hash-control routing0.001394秒另外列。native lowering0.000287秒；七案 graph／compile／timeline／phase／distribution／fault-scan 各別純 elapsed 寫入 journal 並 fsync 後才寫 artifact，完整數值見 [timing](../results/native_lpn_2026-12-06/timing.json)。本輪不是同 CPU／同候選池方法比較，evaluation units 沒有換算成等 CPU。

182 份完整 raw（source/DAG、native/default records、plan/paths、七件 ideal/meta/slices/timeline、完整 correlation／distribution／distance／signature catalogues）封存於 [ZIP](../archives/native_lpn_2026-12-06.zip)，SHA-256 `ed5ccfc060fa8c15c929270cb19c1e2cec1cb878c03c35a675a8895b0cfef166`。31 archives／4,374 檔還原核對一致；前129 frozen runtime、30舊 archives／全部舊結果不改。source／plan／ideal／time-profile／程式 hashes 隨 raw 與 snapshot 保存；noisy／DEM hashes、noise／decoder、counts／CI 均 null，μ=0。

## 原文版本、方法重疊與下一步

| 原始來源 | 本輪用途與差異判定 |
|---|---|
| [DASCOT 2311.18042v3](https://arxiv.org/html/2311.18042v3)／wisq97c12a5 | 原生 endpoint／搜尋／unit-time 基準沿用；完整 boundary/readout 資格是本專案 adapter，不是新搜尋演算法 |
| [O3LS 2604.15099v1](https://arxiv.org/html/2604.15099v1) | lookahead／orientation-aware 排程已有先例；沒有宣稱重現其完整 artifact 或首創 time-aware scheduling |
| [Hamada 2401.15829v6](https://arxiv.org/html/2401.15829v6) | 邊界／路徑／時空幾何已有相關方法；既有部分 kernel/control 不等於原方法公平比較完成 |
| [Litinski 1808.02892v3](https://arxiv.org/abs/1808.02892v3) | 沿用既有版本的 patch 操作協議背景；本輪 HTML／PDF 重取失敗，沒有聲稱完成新的逐頁核對；本輪成本直接由 pinned backend emission 量出 |
| [Stim 2103.02202v3](https://arxiv.org/html/2103.02202v3)；[官方 v1.16.0 flow API](https://github.com/quantumlib/Stim/blob/v1.16.0/doc/python_api_reference_vDev.md#stim.Circuit.flow_generators) | 使用作者提供的 complete stabilizer-flow generators，精確版本／API 已核對；不是本組發明 Pauli 傳播／flow algebra |
| [Aaronson–Gottesman quant-ph/0406196v5](https://arxiv.org/html/quant-ph/0406196v5) | stabilizer tableau／Clifford 模擬是已知工具；signed elimination／Walsh 重建是受限資格 adapter，不叫新 decoder 或新 scheduler |

相關工作的既有重疊／尚未確認 artifact 邊界繼續保留；本輪未提出需要重新救新穎性的成本假說。新增 41 個 focused tests 包含 signed/Y-phase、reset／measurement history、兩位元 entanglement、byproduct 校正、random rank0 outputs、遺漏輸出／錯 gate／noise／feedback 拒絕，並與獨立 TableauSimulator 比較；不能只用同一份 source 互相比對當驗證。

下一次使用已解除的 random-readout／reverse-CX 能力，優先完成**有真競爭**且受 backend 支援的完整公開來源；若被必要 S/T/feedback 擋住，先完成其有協議依據的原語與 supply/classical dependencies，保留完整拒絕分母。固定 development／held-out 家族與完整候選／search-CPU budget 後，才比較原方法與 time-aware 候選。不要繼續在 LPN singleton fronts 或 hs4 動作變體上調參；secondary DEM/readout-sensitive 線保持封存，不新增 noisy pilot、不修改簡報、不聯絡他人。

重播與冷啟動入口見 [結果 README](../results/native_lpn_2026-12-06/README_ZH.md)。
