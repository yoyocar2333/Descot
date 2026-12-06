# 完整公開 graph-state／原生候選與原始隨機讀出

[完整方法／原文／採納判定](../../docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [原生幾何](../../figures/native_graphstate_geometry_2026-12-07.svg) · [完整事件時間](../../figures/native_graphstate_timeline_2026-12-07.svg)

完整固定MQT generator(4,degree2,seed1)保留13原操作／4輸出；CZ逐項H-CX-H展開為21implementation events，不取消12H，保留每個macro predecessor與original source ID。Native wisq97c12a5原driver／enumeration-SA／criticality／Dijkstra及既有observer／port-state patch不改；default hs4 hash重現。三控制全保留，其中兩份互異幾何通過完整source／readout資格；Author與升冪exact duplicate不算獨立source。SCMR3／Hlayers7／30block-z／699TICK／700emitted moments；τ／QEC／ns／terminal classical wall seconds均null。所有data完整lifetime2800patch·moments，protected idle1372。

- [admission freeze](admission_freeze.json)先固定source參數／三控制，之後 [protocol](protocol.json)／[freeze](freeze.json)固定程式、model、完整source／DAG、seed、九個bases及原四輸出的全部characters、fault support／停止規則。Raw `candidate_freeze.json`在任何compile前固定27個candidate×basis records的完整paths／plans／graphs／flows。
- [summary](summary.json)／[27 records](completed_cases.json)：18unique新ideal compiles、18phase、16scans、2full joint distributions。九組boundary是八個source generators＋原應用，不是九個workloads。八個nonempty basis各局部fault-support距離3；original_z rank0沒有deterministic-error observable，distance=null，原四輸出完整16字串各1/16與256exact characters通過。
- [analysis](analysis.json)／[重播腳本](analyze.py)：三個candidate的source／geometry／data waiting／full-footprint資源帳與全部output record依賴；60→44ancilla path faces、bends總20不變。每個source／macro依賴與所有中間XY／graph／slices都保留。Profile-bound critical path恰為700，停止此來源的縮時調參；較少geometry資源的candidate保留。
- [全部raw ZIP分段manifest](archive_parts.json)／[重組工具](restore_snapshot.py)／[artifact hashes](artifact_hashes.json)：1184檔，包括frozen runtime、完整program／原native trials／三個native records與plans、九cases×三控制的ideal／meta／slices／timeline／原source event ledgers、phase／distance／完整readout／signature catalogues與exact aliases。
- [停止v1](../native_graphstate_stopped_v1_2026-12-07/README_ZH.md)：convenience correlation finder拒絕rank0時在physical compile前停下，146檔及2routes／9graph lowerings保留；修正只用作者已有empty-observable compiler API，原兩route按hash／AST exact reuse，另兩控制新做，總4routes，沒有seed／geometry rescue。
- [journal](journal.jsonl)／[分階段計時](timing.json)：每次純elapsed立即fsync，routing／scorer／front-state／lowering／graph／compile／phase／distribution／fault scan分開。Reuse seconds=null、舊timing在停止批與sidecars保留。部分physical資格與software suite重疊，不作exclusive-core／公平CPU比較，evaluation calls不是CPU budget。
- [完整tests](full_test_log.txt)／[software sampler accounting](suite_execution.json)：初次394passed，另 [8個exact-replay tests](exact_replay_test_log.txt)通過；[冷啟動407tests](cold_test_log.txt)含5項transport tests通過。[第二次suite帳](cold_suite_execution.json)與初次分開，兩批共1,098sampler calls／35,624p0或確定性軟體樣本／0stochastic-noise samples與研究0shots分帳。
- [獨立exact重播](verification_exact.json)／[log](verification_exact_log.txt)：27records全通過、18互異exact phase predicates／16scans／2full distributions，0新route／compile／shots。使用已凍結的stabilizer-flow／GF2實作，與主研究的randomized signed-flow baseline不同；legacy 2^-256標籤不當本次呼叫。另 [單一existing circuit preflight](exact_preflight.json)1次，2.8374秒，0新compile／scan／distribution／samples。
- [time profile](time_profile.json)／[scope](adapter_scope.json)／[preservation](preservation.json)：profile／source／plan／ideal／runtime／raw hashes可追；舊homogeneous intake flags／SCMR zero-duration標籤及parse-time fronts保留作舊層次metadata，實際DAG一律使用original_operations／operations的predecessors，physical clocks以本輪events為準。

發布時大型blob傳輸失敗，CLI亦沒有push憑證；因此只將同一ZIP切為7段，原ZIP SHA-256與1184raw bytes完全不變。Legacy manifest保留32份（原31＋停止v1），本輪multipart另1份，共33個logical snapshots／5704raw records。`restore_results.py`還原legacy後，以下`restore_snapshot.py`逐段／整體驗證再無損重組；拒絕覆寫任何不同的既有檔案。[實際傳輸紀錄](publication_transport.json)／[冷重組核對](cold_multipart_restore_log.txt)保留；單一ZIP是本機重組輸出，不需另外下載。

冷啟動使用Python3.12.16及固定requirements：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
.venv/bin/python results/native_graphstate_2026-12-07/restore_snapshot.py
.venv/bin/python results/native_graphstate_2026-12-07/verify_exact.py
.venv/bin/python results/native_graphstate_2026-12-07/analyze.py --verify
.venv/bin/python results/native_graphstate_2026-12-07/plot.py
```

主研究的原signed-flow checker也保留在 `run_native_graphstate.py verify`；它對數千flows的每案檢查較慢，本輪獨立完整重播實際執行上列exact入口，不另稱執行過原慢入口。原方法與新exact verifier的8項小型signed／random／entangled predicate對照另外通過。

**研究0 new shots、μ0**，無新noisy／DEM／MC／decoder或risk成本；counts／CI／noise／decoder／noisy／DEM hashes=null。整個MQT graphstate family固定development，reserved Qiskit held-out不開封，未開始performance-evaluation freeze。保留全部舊結果／原方法比較／T與feedback分母、組員分支與簡報，不加L-turn預設權重或新hs4變體。
