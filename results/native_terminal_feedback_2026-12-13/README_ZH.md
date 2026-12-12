# 完整 qec_sm：終端 Pauli 回授與原生編碼量子時間軸

本輪新增**完整終端條件式 X／讀出轉換 adapter**：公開 `qec_sm_n5` 的 11 條原始指令展開為 14 個事件，保留 4 CX、5 次量測、3 個 `if(syn==...) X`、全部 5 qubits／5 classical bits。量子部分沿用原生 DASCOT 與既有 TQEC path bridge；完整程式由量子部分、controller 與來源事件對應共同構成，不能只拿 CX kernel 或 `.stim` 當完整應用。

實際結果與完整計時見 [summary.json](summary.json)、[timing.json](timing.json)。此來源的四個 CX 全有先後依賴，本輪是必要的完整回授支援增量，沒有競爭排程／縮時收益主張；不在此例調 seed、L-turn 或 reward。既有 120／122／124 TA 比較與停止判定完整保留。

## 本輪實測

| case | SCMR slots | block-z | Stim TICK | emitted moments | 宣告故障通道 | declared-basis exact distance | physical compile wall s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 原 source all-Z | 4 | 12 | 272 | 273 | 1,285,472 | 3 | 23.172129205 |
| Component 全 X 驗證 | 4 | 12 | 272 | 273 | 1,285,472 | 3 | 19.901824208 |

原 source warm compile stage sum **23.198579140 s**，包含 frontend0.003838202、native route0.001869441、lowering0.001586957、graph0.019073422、physical compile23.172129205、hybrid binding0.000081913。是各編譯階段的和，排除 imports、I/O、unit controls、X驗證compile與資格驗證，非端到端 process wall／公平CPU方法比較。Scorer包含於 routing並另列，不重複加總。完整 hybrid time steps **null**。

兩份各1338個具座標qubit indices（Stim num_qubits亦為1338）／3436 detectors／5 observables，全部五個 observables 有 weight3 witness。每份273 moments×5data＝1365 data-patch-moments，含756 protected-idle-patch-moments；中間ancilla以實際slice reservation列出，不從bend猜rotation。全部5 data始終存活至共同readout。

原碼／patch-off paths、counts與RNG全匹配；state-on亦保留相同4slot路徑。當前每模式4orders／4path calls，沒有lookahead、額外搜尋或cap。另有1個舊hs4 hash control：研究共**4 routes／2 physical compiles／2 deterministic fault scans**，0新mapping。驗證／軟體測試內的fixture執行另列，不當研究applications。

原component在|0〉輸入的完整logical outputs為`[1,0,0,1,0]`（c三位、syn兩位），controller依syn=1轉成原來源校正後`[0,0,0,1,0]`；syndrome仍在。任意輸入的32完整POVM effects皆零誤差、完整identity resolution，1024對any-error bijection檢查通過。保存的[完整輸出證據](artifacts/povm.json)比此|0〉例子更強。

## 相對原 DASCOT 改在哪裡

| 部分 | 本輪沿用 | 本輪新增 |
|---|---|---|
| 原生 routing | wisq `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca` 原 driver、enumeration／SA、R1 criticality、Dijkstra／path primitives；只套既有 trace／port-state patch | 沒有新 scorer／搜尋器；[native.diff](native.diff)可直接 review 隔離原碼差異 |
| 完整來源 | 固定 QASMBench revision／原始 bytes；不修改 source gates 或原讀出 | [feedback.py](feedback.py)保留 macro 展開、量子／classical DAG、三個 register-equality guards、全部 source IDs |
| Backend | 既有 `native_port_state.py`、`native_ft_timeline.py`、`native_random_readout.py`、距離驗證器；本輪不修改這些凍結檔案 | `run.py` 接完整來源的量子 component、原生 controls、兩個實際編碼基底；`verify.py`只讀重播 |
| 終端回授 | 已知 Pauli frame／readout deferral | 明確 controller truth table、完整 32 個 POVM effects 等價證明、14-source-event hybrid ledger；controller latency 未指定 |

原始 wisq working copy保持乾淨；新隔離 worktree 為 `../external/wisq-terminal-feedback-2026-12-13`。既有 TA 成本 profile／compiler 沒有改，未將 T 改成 Clifford，也沒有冒用 conditional cube。Frozen backend 的 Y／conditional cube 仍是 `NotImplementedError`。

## 為什麼能保留回授而不用 conditional quantum cube

原來源先做 syndrome 的兩次 Z 量測，再根據 little-endian `syn[0] + 2*syn[1]` 決定 X；其後只有 terminal Z 讀出。X 可延後為對讀出結果的 XOR。這是有先例的受限等價轉換；不適用未實作的 T／S 回授、後續 H／CX、量測覆寫或一般控制流程。Parser 對超出條件的完整來源 fail closed。

| syndrome | 原條件式動作 | 完整輸出 controller |
|---:|---|---|
| 0 | 無 | 保留全部 bits |
| 1 | X(q0) | c0 XOR 1，保留另外四 bits |
| 2 | X(q2) | c2 XOR 1，保留另外四 bits |
| 3 | X(q1) | c1 XOR 1，保留另外四 bits |

Controller 的輸入是**已解讀的 logical component Z bits，含初始 source-X frame**，不是 physical M records。原 `syn` 兩位也保留在完整輸出中。輸出映射在全部 32 個 bitstrings 上是 bijection：1024 個 raw／ideal output pairs 的 any-error 指示完全相同。這只是可靠 controller 下的完整輸出語義等價，不是新的 decoder 或錯誤率改善。

獨立檢查逐一用原始 chronological gate／projector／guard 建 branch Kraus K，與另一條路徑的 component unitary＋controller 比對全部 32 個 `K†K`（每個 32×32）。因此涵蓋任意 5-qubit input density matrix 及相干項，並非只測 |0〉、指定 parity 或選幾個輸入。所有 effects 的和必須是 I。

## 實際時間軸、資源與範圍

來源 SHA256 `dcf8d069188a5cf96a04aaaed23ff6f78e3663523c429609676e066a90332598`，來自 [QASMBench 固定 revision](https://github.com/pnnl/QASMBench/tree/357b942396d5c2b7cbc1c229c585a6ef5ccaebac)；[原來源／license](../../benchmarks/public_2026-11-02/manifest.json)不變。`quantum_component.qasm` 是明確標註的 derivative，不取代原來源；[full_source_ir.json](full_source_ir.json)保留 11→14 macro 對應與三個 guards。

5 個 data patches 固定在 spacing3 的 15×15 board，全部 live，無 magic factory／額外 cap／移動或每彎懲罰。原生 4 fronts 各只有 1 CX／1 candidate；保留原 enumeration／SA 參數與 seed1，各模式一次，未刪合法並行候選。[protocol.json](protocol.json)／[freeze.json](freeze.json)在研究 routing／physical compile 前固定程式、來源、layout、完整 Z／X basis、原控制、預算與停止規則。原生 route timeout300秒是編譯停止規則，不是硬體 cap。

| 量 | 定義 |
|---|---|
| SCMR routing time steps | 原生量子 component 的 4 slots；不是完整 hybrid makespan |
| H layers | 本 component 沒有 H，為 0 |
| template blocks-z | 實際 native-path lowering 為 12 |
| Stim TICK／emitted moments | 實際 pinned compiler 量子電路各自列欄；兩者不是同一計數 |
| 完整 hybrid time steps／LS τ／QEC rounds／ns | `null`；未取得 classical hardware latency／合法轉換 |
| compile wall seconds | warm imports 後 frontend＋native routing＋lowering＋graph＋physical compile＋hybrid binding，列出每個成員；控制與資格驗證另計 |

量子部份全部 data lifetime、protected idle、ancilla 中間 footprint／path、每個 compiler slice 都保留。三個 guards 必須等原 syndrome 量測結果可用；其後 source data outputs 的 materialization 也需等待 frame。`hybrid_ledger.json`將這些依賴與未知 classical latency 明列，不設為 0，也不把一個 Stim TICK 當 QEC cycle。

兩個 boundary cases 是同一 component 的資格驗證：原始 all-Z 讀出與全 X channel case，各覆蓋五個 generator，共十個 signed source generators；全 X 不是新 application。距離證書範圍為 frozen local Pauli fault set／declared full basis，不含 controller hardware faults；不證明一般 arbitrary-input fault-tolerance theorem。完整 POVM 語義、量子 structural distance 與完整 hybrid 執行時間是分開的門檻。

## 文獻差異與未確認部分

本輪重讀原始論文／官方 artifact，而非將讀出 XOR 改名成創新：

| 精確版本 | 重疊與採用範圍 | 本輪未聲稱完成 |
|---|---|---|
| [DASCOT arXiv2311.18042v3，2025-04-28](https://arxiv.org/html/2311.18042v3) §2.1／§4，wisq97c12a5 | 原生 front／SCMR slots、criticality 與 path search 全沿用 | 原抽象 slot 不等於完整 hybrid FT time |
| [Paler et al. arXiv1401.5872v1，2014-01-23](https://arxiv.org/html/1401.5872v1) §V；[DATE2014 官方出版版](https://past.date-conference.com/proceedings-archive/2014/PDFFILES/05.6_7_IP2-19.PDF)，DOI10.7873/DATE2014.137 | 已有 software Pauli tracking／延後 corrections 並重新解讀 outputs；本輪是受限來源 adapter／完整語義驗證 | 不稱新 Pauli 規則；arXiv 標題為 Software Pauli Tracking for Quantum Computation，出版標題為 Software-based Pauli Tracking in Fault-tolerant Quantum Circuits，兩版本不混同 |
| [Litinski arXiv1808.02892v3，2019-02-03](https://arxiv.org/html/1808.02892v3) §1／§5–6 | Pauli／Clifford corrections、classical processing 與領先階時間帳已有討論；本輪保留 latency 未知 | 不假設 reliable controller 等於零延遲；不轉換成固定 QEC／ns |
| [O3LS arXiv2604.15099v1，2026-04-16](https://arxiv.org/html/2604.15099v1) §II-B／III-C | patch orientation／movement／time-aware 與 lookahead 有先例 | 未重現其完整 artifact／相同 CPU 效能，不稱首次方向／時間感知 |
| [Hamada et al. arXiv2401.15829v6，2026-04-06](https://arxiv.org/html/2401.15829v6) | 三維 lattice-surgery path scheduling 為已知相關工作 | 本輪無此方法重新實作或 novelty clearance |

其他方法與尚未清除重疊仍沿用[既有文獻門檻](../../docs/RELATED_WORK_2026-11-16_GATE_ZH.md)，查無新文章不構成首創。Backend 固定 TQEC `50fa2210597632a79bd266b56a5fb8d9b00747bb`／Stim1.16.0／FIXED_BULK／k1；`fixed_bulk.py`與`fixed_boundary.py`的 Y／conditional cube 實作缺口仍在，不據此推論協議不存在。

## 測試與凍結保留

Python3.12.16／固定依賴；完整 `pytest -q tests` **474項通過，306.53秒**，包含12項新contracts。先前未限路徑的`pytest -q`收集到封存runtime的同名測試，10個collection errors原樣保存在`tests_collection_attempt.txt`；改用既有正式`tests/`入口後全數通過，沒有刪除或改寫封存檔案。[只讀重播](verify.txt)亦全部通過，沒有重新搜尋／編譯／掃描。

先前238項SNAPSHOT檔案逐byte保留；新[SNAPSHOT.json](SNAPSHOT.json)延續這些hash並加入本輪程式／source／protocol／plan／time-profile／完整raw與單一日期紀錄。五個可維護導航頁不凍結成current-byte artifacts，既有publication歷史規則不變。研究 journal 使用UTC，文件日期用Asia/Taipei（2026-12-13）。

## 重播與下一步

```bash
.venv/bin/python results/native_terminal_feedback_2026-12-13/verify.py
.venv/bin/python -m pytest -q tests/test_terminal_feedback.py
.venv/bin/python -m pytest -q tests
```

`verify.py`只讀保存的 native paths、source／full event ledger、compiler slices、完整 generator／輸出語義與故障 signature catalog；不啟動 router、compile、fault channel 重掃或任何 sampler。`run.py prepare/run`只用於新設計的乾淨輸出／隔離 worktree；遇到舊 protocol／artifacts 即拒絕，不覆蓋 frozen 交付。

舊 active physical profile **3／10**、QASMBench TA **2／7**拒絕分母不改寫；本輪 terminal-Pauli hybrid extension **1／10**另列，量子／輸出資格與未定的完整 latency 清楚分開。全部已見來源只屬 development，held-out sealed。下一步先找必要的完整 protocol／controller-latency 或 backend gate 支援，再推原定完整公開、含 T 與公平原方法比較；不在此無競爭來源做 reward 搜尋。

本輪 **0 new shots、0 MC／decode／DEM calls**，noise／decoder／counts／CI／noisy／DEM hashes 為 null，μ=0。沒有更動同學分支、已交簡報、舊 frozen raw 或次要研究停止判定。新程式／raw集中於此目錄，只重用三個導航入口。
