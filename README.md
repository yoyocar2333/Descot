# Improving DASCOT Routing

**2026-12-03五份補件核對：** [補件位置、重播與更新判定](docs/PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md)。Dev分支eed8107的四QASM／Pure2 JSON已收到，與固定XZ程式組合後，14來源原報表JSON／Markdown逐byte重建。新增8個模型全完成；Throughput四例全吻合，Compact的QFT122對119／adder43對44差異保留，沒有調參救表。缺件阻擋解除，其他完整FT／公平資源門檻保留；0 new shots。

**2026-12-03同學XZ新版審查：** [進展、實測與局部對接建議](docs/PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md) · [30份模型raw／固定來源／guard](reviews/xz_tactical_2026-12-03/README_ZH.md)。20／20現有Compact／Throughput表列模型指標重現，端口約束已補；完整來源／protocol及共同資源尚未對齊。新增completion guard拒絕兩份未完成的current-Pure2回傳值，5項測試通過。採納候選／state／trace接口，暫不整支merge或採用FT效能headline；0 new shots。

**2026-12-03完整來源位置轉移：** [操作、原文與時間判定](docs/NATIVE_IDENTITY_MOVE_2026-12-03_ZH.md) · [raw／凍結／重播](results/native_identity_move_2026-12-03/README_ZH.md)。完整hs4保留32操作／4輸出，新增q0末端純I位置轉移及等長hold，五組完整basis、相位／位置probe及局部故障距離3皆通過。320項測試及10件獨立重播通過；全輪10次新ideal compiles、0新研究route、**0 new shots／μ=0**。兩者699TICK，原636TICK基準保留：完成受限操作資格，沒有makespan改善；未完成online移動／identity rotation／τ換算。驗證器修正與連線中斷的完整原始批次、重用及未知呼叫均分帳封存。

**2026-12-03實際路徑距離資格：** [完整證書與方法範圍](docs/NATIVE_FAULT_DISTANCE_2026-12-03_ZH.md) · [raw／重播](results/native_fault_distance_2026-12-03/README_ZH.md)。五份固定完整hs4 ideal／basis circuits，每份1,370,956個局部故障通道均排除weight1／2未偵測輸出翻轉，全部4 observables有weight3 witness：所定fault set／basis下距離3。310測試及5份獨立重播通過；沒有noise／DEM／sampler或新route／physical compile，原636TICK不變、0 new shots、μ=0。Identity rotation／movement與通用時間換算仍待實作。

**2026-12-02同學plan1202審查：** [採納建議、原碼問題與文獻核對](docs/PEER_PLAN1202_REVIEW_2026-12-02_ZH.md) · [200次模型重播／raw／9項input guard驗證](results/plan1202_peer_review_2026-12-02/README_ZH.md)。固定peer6e311db，全部表列ticks重現；322→177屬其抽象模型。保留動態移動原型與可視化，先修完整來源、surface-code協議及真實gating，再評估正式整合；不覆蓋現有原生DASCOT主線。0 new shots。

**2026-12-02原生方向與實際路徑：** [原碼diff、結果與圖](docs/NATIVE_PORT_STATE_2026-12-02_ZH.md) · [raw／重播入口](results/native_port_state_2026-12-02/README_ZH.md)。原生front讀取完整來源H方向，全部選中XY頂點原樣進backend；2份default records對上既有paths／counters／RNG。5份完整ideal／相位／probe驗證通過；中斷後原117runtime／167raw／ZIP hashes完整找回，不重跑研究批次，恢復環境後的tests另存log。原3routes／5ideal compiles、0 new shots；main仍636TICK，未宣稱排程收益，nominald3與未量測fault distance分開。

**2026-12-02完整來源FT時間軸：** [實作、實測與原碼界線](docs/NATIVE_FT_TIMELINE_2026-12-02_ZH.md) · [結果／raw／重播入口](results/native_ft_timeline_2026-12-02/README_ZH.md)。重建前次失聯的未提交增量，新run完整保留hs4的32操作與4輸出；原生2群組接到7H layers／27block-z／636TICK，20個logical-H牆型交換及完整存活／中間footprint可追溯。282項既有回歸＋10項本輪測試通過，獨立raw replay通過。1新route／1physical compile、0 new shots、μ=0。這是受限canonical-path銜接，下一步接原生方向state／path，不宣稱新scheduler收益。

**2026-11-30報告後方向：** [原生DASCOT、容錯電路與可驗證時間成本](docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md)。報告已結束，舊簡報保留；依最新教授／助教回饋，先對齊logical input、SCMR time steps與lattice-surgery makespan，再於原生程式作可review的小改動。L-turn先作未驗證診斷，不直接加預設懲罰。

**2026-11-30原生trace實作：** [15行作者原碼patch與完整契約](docs/NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) · [實測更新](docs/updates/2026-11-30-native-trace.md)。原碼／patch關閉／patch開啟共252次完整路由，各84/84對上舊Author hashes，搜尋counts與最終RNG亦相同；保留2724個觀測slots。原SCMR時間／佔用已可追溯，同來源FT事件時間模型為下一門檻。0 new shots。

**2026-11-28 research increment:** [完整公開BV的原作者joint-PPM控制](docs/updates/2026-11-28-circls-partial-bv.md). 32 frozen main native compilations preserve both original outputs and the unmeasured flag. Complete literal readout, signed inputs and distance3 pass; 0 new shots. Presentation files and prior results are unchanged.

**2026-11-28 presentation v4:** [成果優先講稿／問答](presentations/2026-11-30/README_V4_ZH.md) · [最新引用對照](presentations/2026-11-30/REFERENCES_V4_ZH.md) · [敘事更新記錄](docs/updates/2026-11-28-presentation-positive-framing.md). The presentation leads with measured routing gains and uses ablations to explain their source. Scientific records are unchanged; 0 new shots.

**2026-11-28 presentation references:** [完整書目與逐頁對照](presentations/2026-11-30/REFERENCES_ZH.md) · [21頁新版講稿／問答](presentations/2026-11-30/README_V3_ZH.md) · [引用更新記錄](docs/updates/2026-11-28-presentation-references.md). Three formal papers plus three fixed software/data snapshots; no new experiments.

**2026-11-28 direct native control:** [Author + Two-step result and decision](docs/updates/2026-11-28-author-native-two.md) · [最新方法計畫](docs/AUTHOR_NATIVE_TWO_PLAN_2026-11-28_ZH.md). 504 additional routing executions; 84/84 author schedule hashes reproduced. Native lookahead remains a development control, with no fixed-CPU win established. 0 new shots.

Current priority: follow the [2026-11-30 post-report native/time-model direction](docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md). The delivered routing result and presentation remain preserved: [11/28原目標計畫](docs/ORIGINAL_OBJECTIVE_PLAN_2026-11-28_ZH.md) · [公開比較與完整證據](docs/updates/2026-11-28-original-objective.md) · [講稿與問答](presentations/2026-11-30/README_ZH.md).

Historical 11/28 routing increment: Python3.12.14, 264 tests passed, 1,260 successful routing executions, **0 new shots**, 0 physical compilations. Public order-search gain is separated from lookahead gains and overhead. Later test/results counts are in dated updates. Branch: `research/2026-11-16-problem-driven`.

The sections below preserve the historical research and physical/decoder results for the **2026-11-09** report. The repository is named `Descot`; the underlying compilation method is **DASCOT**.

**中文導覽：** [11/4 第二份完整公開電路／隨機輸出與幾何比較](docs/updates/2026-11-04.md) · [11/4 文獻差異](docs/RELATED_WORK_2026-11-04_ZH.md) · [11/3 公平完整 DAG 對照](docs/updates/2026-11-03.md) · [11/2 完整候選與新幾何風險 pilot](docs/updates/2026-11-02-risk-pilot.md) · [11/2 完整公開 hs4_n4 整合](docs/updates/2026-11-02-public-hs4.md) · [11/6 前完成、11/9 報告的進度規劃](docs/ROADMAP_2026-11-09_ZH.md) · [11/2 不同排程的完整電路比較](docs/updates/2026-11-02.md) · [11/2 助教回饋與提前交付](docs/updates/2026-11-02-plan.md) · [公開 benchmark 與創新候選](docs/BENCHMARK_AND_NOVELTY_PLAN_ZH.md) · [11/1 受限路由轉譯](docs/updates/2026-11-01.md) · [10/31 三位元與儲存實測](docs/updates/2026-10-31.md) · [10/30 連續 CNOT](docs/updates/2026-10-30.md) · [Phase 1 詳細講稿與理解補充](docs/phase1/PROGRESS_ZH.md)

**Historical completion deadline (superseded):** all planned research deliverables and final presentation materials are due **2026-11-05 23:59 Asia/Taipei**, before Nov 6. The formal presentation remains Nov 9; Nov 6-8 are reserved for rehearsal and explicit corrections. See the roadmap for evidence gates and acceptance criteria.

## Historical results (through Nov 9; see current links above)

- **Nov 9 report:** [Final evidence and delivery index](docs/updates/2026-11-05.md) · [TA feedback revision](docs/updates/2026-11-09-ta-feedback.md). The matched parity pilot freezes Bell(6) calibration before eight new complete Bell(4) and QASMBench cat(4) circuits. It tests a capped first-front choice and explicitly abstains on the distinct chain topology.
- **Routing:** bounded two-step lookahead, explicit score/budget accounting and controlled comparisons. 540 configurations / 1,620 executions; all schedules validated. On 24 held-out synthetic input/layout/seed pairs, median routed depth changes by **-3.69%** versus our one-step control with the same per-decision evaluation budget (16 wins, 8 ties, 0 losses). Versus the pinned author original: -2.42% (13/9/2).
- **Isolated CNOT calibration:** a spatial-bridge extension of pinned TQEC CNOT graphs; 32 settings / **3,200,000 shots**, signed-input/fault checks, graphlike distance diagnostics, counts and 95% Wilson intervals.
- **Continuous CNOT composition:** same-pair chains of 1/2/3 physical CNOTs, X/Z basis, d=3, spans 1/3 and p=0.001. **12 settings / 240,000 additional shots**; complete circuits sampled and decoded together. Even-length chains have ideal identity action. These deliberately unoptimized circuits are validation fixtures, not application workloads.
- **Three live qubits and storage:** CNOT(0,1) then CNOT(1,2), with aligned input/output times and spectator memory. X/Z, d=3, spans 1/3, zero/one extra storage block: **8 settings / 800,000 additional shots**. Complete-circuit any-observable failure increases in all four matched storage contrasts; counts and Wilson intervals are recorded. This remains a supported geometry, not arbitrary-route lowering.
- **Restricted route-to-circuit adapter:** 18 real-router configurations on declared custom layouts produce 72 supported requests and 8 unique validated physical circuits. Source paths may be normalized inside exclusively reserved empty corridors. Timing is an explicit template policy. Exact ideal/noisy circuit hashes permit reuse of the Oct 31 full-circuit calibration; **zero new Monte Carlo shots**. The full Phase 1 workloads remain outside this two-gate profile (0/540 records; 20 input/layout definitions). This is contract validation, not a scheduler-performance result.
- **Full-schedule pilot:** a conservative forward-CNOT layer profile supports parallel operations, stretched L bridges and protected live memory. Nine source schedules / 18 requests / 14 unique complete circuits / **1,400,000 new shots**. Both a shorter and a longer two-step development fixture are retained; these deliberately selected cases are not held-out algorithm-performance evidence. The author-search comparison uses the same new reservation primitive, not the unmodified author router.
- **Public workloads:** seven complete pinned QASMBench sources, expanded custom definitions, retained classical/measurement dependencies, and reproducible DAG/support audit. Complete `hs4_n4` now retains all 20 H, 4 virtual-X frame updates, 4 CX and 4 original terminal measurements. Four predeclared full-circuit controls / **400,000 new shots**; signed Z inputs, conjugate-X physical validation, original classical outputs and distance-3 checks. Validated public-source coverage is **1/7**; remaining sources keep explicit boundaries. These controls are not held-out scheduler-performance evidence.
- **Offline candidate selector:** all 13 complete hs4 candidates at development spacing3, pre-test-frozen choices and 7 geometry-held-out spacing5 controls; 17 newly sampled circuits / **1,700,000 additional shots**, plus 300k reused development shots. The unguarded waiting feature reduces error by 3.642 percentage points within matched serial controls; the guarded selector ties and all unrestricted selectors choose the same parallel plan. This is not unseen-workload or online DASCOT performance evidence; mu=0. See the linked update for exact scope, CIs, counts and remaining work.
- **Second complete public workload:** pinned MQT Bench Bell(6), all 3 H / 3 CX / barrier / 6 measurements retained; 13 legal H-first candidate plans. Thirty prospective algorithm settings plus parallel/serial controls at spacing3/5. Random original outputs are preserved; metric is three independent ZZ correlations, not all-bitstring correctness. Full signed inputs, all12 X/Z generators and distance3 validated. See the dated update for counts, confidence intervals, resource trade-offs and remaining risk-calibration work. Total validated source coverage:2/8 across the pinned QASMBench+MQT sets.
- **Tests:** 124 tests pass locally; GitHub CI and full raw-replay evidence are recorded in the newest update.
- **Historical increment branch:** `research/2026-11-02-public-risk-pilot`; default `main` is unchanged; the research branch contains the full current increments. The exact pre-test local commit is retained in a hash-verified Git bundle.

![Full-schedule development pilot with 95% Wilson intervals](docs/figures/full_schedule_pilot.png)

The routing and quantum components have separate validated scopes. **The scheduler quantum-risk weight remains zero** until a supported route-to-physical-circuit adapter and complete schedule composition are validated. A TQEC bridge span is not a DASCOT hop count. These rates are basis-specific logical-observable-set failures, not state/process fidelity.

## Current routing evidence replay

See [replay and fresh rerun commands](results/original_objective_2026-11-30/README_ZH.md). `restore_results.py`, `verify_original_objective.py` and the presentation evidence checker replay preserved records with **0 new routing runs and 0 new shots**.

## Setup and reproduce

Use **Python 3.12** and git. Tested locally on Python 3.12.14. The NumPy/SciPy lock requires Python >=3.12.

```bash
bash setup.sh
source .venv/bin/activate
python restore_results.py
python -m pytest tests -q
python report_bell_benchmark.py
python verify_results.py
python run_routing.py --output results_fresh/routing
python run_surgery.py --output results_fresh/surgery --shots 100000
python run_composition.py --output results_fresh/composition --shots 20000
python run_three_qubit.py --output results_fresh/three_qubit
python report_public_clifford.py
python run_public_clifford.py --output results_fresh/public_hs4
python report_schedule_pilot.py
python run_public_audit.py --output results_fresh/public_audit
python run_schedule_pilot.py --output results_fresh/schedule_pilot
```

`setup.sh` installs the pinned dependencies and clones the pinned wisq source into `../external/wisq`. Set `TASK_PYTHON` if your Python 3.12 executable has another path. On Windows, use `py -3.12 -m venv .venv`, install `requirements-lock.txt` with that environment, and clone wisq at the pinned commit into `../external/wisq`.

Runners resume records already present in the selected output directory. **Use a fresh output directory to resample or retime.** The recorded inputs and mappings are frozen. Routing time measurements and quantum sampling are separate studies. The isolated routing timing pass should run without other local heavy benchmarks; the host itself is shared.

## Data and snapshots

Small records, inputs and summaries are directly versioned. Large raw schedules/circuits are stored in compressed milestone snapshots to keep the working tree readable:

- `archives/phase1_snapshot.zip`: frozen Phase 1 source and all 540 routing schedules, 32 CNOT settings and 72 isolated timing records.
- `archives/composition_2026-10-30.zip`: all 12 continuous-chain settings, ideal/noisy circuits, DEMs and counts.
- `archives/three_qubit_2026-10-31.zip`: all 8 three-live-qubit storage settings, circuits, DEMs, protocol and source provenance.
- `archives/adapter_2026-11-01.zip`: source routes, 72 requests/certificates, exact full-circuit reference checks, rejection and coverage records; no duplicate sampling.
- `archives/schedule_pilot_2026-11-02.zip`: all 18 requests/certificates, 14 complete ideal/noisy circuits and DEMs, 1.4M sampled shots, pre-noise fixture selection, isolated routing timing, record audit and test log.
- `archives/public_hs4_2026-11-02.zip`: complete public source integration, four ideal/noisy circuits and DEMs, 400k shots, signed/conjugate-generator validation, original classical readout, provenance, timing and audit.
- `archives/public_candidates_2026-11-02.zip`: exact candidate pool, complete development/geometry-held-out circuits, frozen choices, raw counts, certificates, selector timing and audits.
- `archives/public_candidates_pretest_2026-11-02.bundle`: exact pre-test Git objects; restoration imports evidence without moving a working branch.
- `archives/public_bell_2026-11-04.zip`: all complete Bell circuits, DEMs,400k shots, full12-generator validation, frozen plans and independent routing timing.
- `archives/public_bell_pretest_2026-11-04.bundle`: exact pre-label source/design commit; imported using its HEAD ref without moving the working branch.
- `archives/manifest.json`: exact archive SHA-256 and byte counts.

`restore_results.py` verifies the archives and restores result files without overwriting different existing files. The Phase 1 snapshot source is historical; the repository root is the current development source. GitHub's **Code → Download ZIP** contains both current source and these complete snapshots.

Historical strict source-hash audits must use their historical source: for the Nov2/3 public candidate reports, check out `ba77e98574c0c7104027ff03ec56189334fc7cb7` in a separate worktree, restore its snapshots, then run its reports. The current compiler extends barrier and complete-generator support; a fresh hs4 ideal/noisy/DEM replay remains exactly identical (see `docs/validation/2026-11-04-hs4-compatibility.json`). Frozen result files are not rewritten.

## Main files

| File / directory | Role |
|---|---|
| `lookahead.py`, `SCORE_SPEC.md` | Bounded score, candidate stream and budget definition |
| `run_routing.py`, `validation.py` | Paired abstract-routing experiments and independent legality checks |
| `surgery.py`, `run_surgery.py` | Isolated TQEC-backed CNOT geometry adapter and Monte Carlo |
| `composition.py`, `run_composition.py` | Continuous same-pair CNOT chains and logical-action checks |
| `three_qubit.py`, `run_three_qubit.py`, `report_three_qubit.py` | Non-cancelling three-live-qubit geometry, storage, full-circuit sampling and audit |
| `route_adapter.py`, `run_adapter_validation.py`, `report_adapter.py` | Fail-closed restricted synthesis, actual-router interoperability and exact full-circuit reuse |
| `schedule_circuit.py`, `schedule_adapter.py` | Bounded forward-CNOT layers, full reservations and memory, complete per-component observable basis |
| `run_schedule_pilot.py`, `report_schedule_pilot.py` | Predeclared positive/negative development comparisons, complete-circuit sampling and record audit |
| `public_clifford.py`, `public_readout.py`, `run_public_clifford.py`, `report_public_clifford.py` | Complete H/X/CX public-program implementation, oriented patches, exact Pauli frame/classical outputs, process validation and complete-circuit controls |
| `run_public_audit.py`, `benchmarks/` | Complete pinned public inputs, dependencies and physical support audit; transparent development-fixture selection |
| `qec_lookup.py` | Strict condition-matched isolated-gadget lookup; no extrapolation |
| `verify_results.py` | Frozen Phase 1 record audit without resampling |
| `make_composition_report.py` | Audit chain records and regenerate the dated Chinese report/figure |
| `results/analysis`, `results/surgery`, `results/composition` | Recorded results, counts and summaries |
| `docs/updates` | Chinese progress explanations; no routine slide regeneration |

## Provenance and interpretation

The base CNOT graph, graph composition and physical compiler are **TQEC upstream work**. Our additions are the bounded scheduler and controls, spatial-bridge adapter, composition/route-interface validation, calibration runners and result records. The two-CNOT identity fixture is retained physically to check composition; a logical optimizer could remove it.

Stim samples complete circuit faults. Decoding uses ordinary uncorrelated PyMatching MWPM on a decomposed DEM, without postselection. One shot fails if either selected correlation observable is mispredicted. Wilson intervals cover finite-shot uncertainty under the circuit/noise/decoder model. The TQEC uniform-depolarizing model differs from the earlier four-channel memory model; lookup values are never pooled across model IDs. Equal seeds alone do not ensure identical samples across package versions, SIMD widths or batching.

## References

- Molavi et al., *Dependency-Aware Compilation for Surface Code Quantum Architectures*. [Paper](https://arxiv.org/abs/2311.18042v3), [DOI](https://doi.org/10.1145/3720416).
- [wisq](https://github.com/qqq-wisc/wisq), commit `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`.
- [TQEC](https://github.com/tqec/tqec), commit `50fa2210597632a79bd266b56a5fb8d9b00747bb`; [original CNOT](https://tqec.github.io/tqec/gallery/cnot.html).
- Gidney, *Stim: a fast stabilizer circuit simulator*, [Quantum 5, 497 (2021)](https://doi.org/10.22331/q-2021-07-06-497).
- [PyMatching documentation](https://pymatching.readthedocs.io/en/stable/toric-code-example.html).

Third-party license texts accompany the repository. The [frozen Phase 1 reproduction notes](docs/phase1/REPRODUCTION.md) describe that milestone separately.

### 2026-11-03 complete-public-DAG controls

See [the Traditional Chinese update](docs/updates/2026-11-03.md). Author-profile search, one-step and two-step now retain the entire original hs4_n4 instruction DAG and oriented full footprints. All 30 configurations select the same parallel circuit; two geometries recompile to exact prior circuit hashes, so new noisy shots are zero. Prior risk-pilot raw artifacts and provenance are restored; cross-workload risk validation and multi-geometry calibration remain open. Publication is on `research/2026-11-02-public-risk-pilot`; main is unchanged.
