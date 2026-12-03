# 原生 front 間移動與後續完整來源操作

[完整方法／來源／原文／決策](../../docs/NATIVE_MOVING_FRONT_2026-12-04_ZH.md) · [adapter](../../native_moving_front.py) · [凍結／執行／重播](../../run_native_moving_front.py)。完整公開 hs4：32 source ops／4 原始 outputs；固定 board11×11、初始 mapping、seed1、原 enumeration-SA／criticality／Dijkstra。q0 在 source CX8／9 後、20／21 前作三 block-z I-transfer `(0,0)→(1,0)`，其他 data 持續存活，原兩組並行 CX 都保留。

五個完整 basis 全數來源／phase／位置／宣告 fault support 距離3通過，每件1,436,863局部通道。所有699TICK／700moments／30block-z；原636TICK基準保留且較好，沒有時間／decoded-error收益。Contact bends四條皆2，不採納L-turn成本或為此例調seed／權重。這是固定操作資格，不是移動 selector 或新協議；T／feedback／identity rotation及τ／QEC／ns仍未支援。

- [protocol](protocol.json)／[freeze](freeze.json)：125份runtime／tests／lock、backend／來源／模型、完整basis、native參數／seed／停止規則，及第一批全部檔案hash。Exact selected paths／graphs於 raw `compile_freeze.json` 在編譯前另凍結。
- [summary](summary.json)／[comparison](comparison.json)：完整結果、各 CX 原／新 paths／長度／明確定義的 bends、完整 source IDs、時間及未移動基準。
- [timing](timing.json)／[case timing](case_timing.json)／[journal](journal.jsonl)／[execution accounting](execution_accounting.json)：routing／scorer／front-state／native lowering／graph lowering／physical compile／timeline／phase／distance分帳。Reuse秒數null，原perf-counter仍保留，不當0成本。
- [artifact hashes](artifact_hashes.json)／[raw ZIP](../../archives/native_moving_front_2026-12-04.zip)：191檔，兩份完整native records、source／plan／paths／compile-freeze、五份ideal／meta／31個emitted slices／timeline／資格／distance與signature-class catalogues。
- [第一次停止ZIP](../../archives/native_moving_front_attempt1_2026-12-04.zip)：168檔，125份原runtime、第一份完整compile、raw／protocol／journal／traceback。漏接leading QUBIT_COORDS導致時間帳重組拒絕；修帳及回歸測試後重用相同兩route／一compile，不換geometry／seed／basis。v2新做四個compiles／五phase／五structural scans；全輪2routes／5unique compiles／5phase／5scans，獨立重播另列。
- [archive info](archive_info.json)／[preservation](preservation.json)：原122 frozen runtime／25 archives不變；新增兩archives後27份、3681檔還原比對一致。

冷啟動使用 **Python3.12.16**，安裝同一個 `requirements-lock.txt`（59個版本與固定TQEC commit）；不能拿舊3.12.14的計時當相同環境。先還原全部hash-verified raw，再compile-free重播：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
.venv/bin/python run_native_moving_front.py verify
```

`verify` 核對完整frozen code／backend／兩批raw hashes，重建動態plan／graph／完整時間軸，重做五份相位／位置probe／局部fault certificates，**0新routing／physical compile／Monte Carlo／研究shots**。包含五次Stim signed-baseline checks及五次deterministic structural scans，非decoder評估。

若需重現「兩route及首份compile exact reuse、四新compile、五資格」續接設計，用新output，勿覆寫凍結結果：

```bash
.venv/bin/python run_native_moving_front.py prepare --output results/native_moving_front_reproduction
.venv/bin/python run_native_moving_front.py run --output results/native_moving_front_reproduction
```

研究 noise／decoder／counts／CI／noisy hash／DEM hash=null、μ=0，**0 new research shots**。軟體回歸為既有p=0／deterministic fixtures，sampler呼叫與樣本另記在`suite_execution.json`；沒有新增noisy pilot或DEM成本。完整suite與獨立重播在主研究計時後才並行，不能當公平CPU比較。

發布前驗證：**328 passed（275.86秒）**，五份獨立重播全通過（239.400秒）；重播增加五個signed-baseline checks／五次structural scans，全輪含重播共10次phase／10次structural scans，研究compile仍5次、route仍2次。[完整驗證帳](verification.json)／[suite log](full_test_log.txt)／[replay log](verification_log.txt)／[發布快照](snapshot.json)可核對。軟體回歸wrapper只記帳不改測試：549次sample calls，共17,812份p=0／確定性probe樣本，0 stochastic-noise test shots，與研究 **0 new shots** 分開。27archives／3681檔還原一致；全部舊122份explicit runtime hashes不變。
