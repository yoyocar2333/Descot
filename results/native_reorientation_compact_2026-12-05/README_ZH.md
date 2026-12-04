# 完整來源中的原生兩block-z identity move-rotation

[完整研究說明／來源／原文／決策](../../docs/NATIVE_REORIENTATION_2026-12-05_ZH.md) · [操作及source／physical state](../../native_reorientation.py) · [移除可選memory的嚴格幾何檢查](../../native_reorientation_compact.py) · [freeze／執行／replay CLI](../../run_native_reorientation_compact.py)。

本輪將固定TQEC `gallery.move_rotation` 的兩block原語接到原生DASCOT完整hs4：q0 `(0,0)→(1,1)`、physical orientation0→1，logical action=I。完整32操作／4輸出、20source-H pipes、兩組各兩個parallel CX、全data／ancilla lifetime與classical DAG均保留。這是受限move-rotation，**不是原地rotation、新protocol或selector**；初始orientation0的完整physical資格與orientation1的軟體幾何等價檢查分開。

原生兩block版本五份完整basis circuits皆678TICK／679moments／29block-z／588-site union／2716data patch·moments／686protected idle；原始636TICK無移動仍較好。額外memory控制699TICK完整保留，不用它製造相對原論文的收益。每件1,397,212個局部fault channels，五件皆通過source／phase／位置probe及宣告basis／fault-set距離3；τ／QEC／ns仍null。

- [protocol](protocol.json)／[freeze](freeze.json)：129份runtime／test／lock、全部basis、模型、原語gallery hash、舊padded資料與停止批次全部hash；精確plan／paths／graphs在raw `compile_freeze.json`編譯前另凍結。
- [summary](summary.json)／[comparison](comparison.json)／[時間圖](../../figures/native_reorientation_2026-12-05.svg)／[time profiles與hashes](time_profiles.json)：完整clock／資源／勝平負及幾何紀錄；五basis不是五個workload。
- [execution accounting](execution_accounting.json)／[timing](timing.json)／[journal](journal.jsonl)：全輪2native routes、10unique ideal compiles、10phase／10structural scans；本目錄0新routing、2exact reused native records、5**新**physical compiles／5資格／5scans，沒有把native cache當新結果或免CPU。
- [artifact hashes](artifact_hashes.json)／[raw ZIP](../../archives/native_reorientation_compact_2026-12-05.zip)：186檔，完整input／native paths／state、29block-z／30emitted slices、五份ideal／meta／timeline／qualification／distance／signature classes。
- [padded控制](../native_reorientation_2026-12-05/README_ZH.md)／[padded raw ZIP](../../archives/native_reorientation_2026-12-05.zip)：五件完整699TICK控制與首次原生routing都保留。
- [首次compact停止ZIP](../../archives/native_reorientation_compact_2026-12-05_attempt1.zip)：134檔，原129份runtime／protocol／journal／traceback；在tuple／JSON-list state比較處停止，0新route／lowering／physical compile／phase／distance。修canonical JSON及回歸測試後另freeze，沒有改source／paths／graphs／seeds／basis。
- [archives](archive_info.json)／[保留檢查](preservation.json)：30份archives／4192檔還原一致，原125份explicit frozen runtime與27舊archives保留。

冷啟動使用 **Python3.12.16** 與原 `requirements-lock.txt`，先還原全部raw再重播；verify不需要重新clone wisq或QASMBench：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
.venv/bin/python run_native_reorientation_compact.py verify
.venv/bin/python -m pytest tests/test_native_reorientation.py tests/test_native_reorientation_compact.py -q
```

`verify` 重建完整dynamic state／paths／graph／timeline，重做五個signed-baseline phase checks及五次structural scans，**0新routing／physical compile／noise／DEM／Monte Carlo／研究shots**。完整suite必須限定`tests/`，避免誤收封存runtime中的同名test。

需要在新目錄重現兩block版本的五次新compile時：

```bash
.venv/bin/python run_native_reorientation_compact.py prepare --output results/native_reorientation_compact_reproduction
.venv/bin/python run_native_reorientation_compact.py run --output results/native_reorientation_compact_reproduction
```

這條入口使用hash-verified原padded native paths／state，每個front的新舊mapping／physical orientation完全相同，不重新搜尋。只有duration／optional memory有差異。未啟用time-aware reward或同CPU策略比較；readout／T／feedback／magic-state及新公開競爭家族門檻仍保留，未開封held-out。研究 **0 new shots、μ=0**，noise／decoder／counts／CI／noisy hash／DEM hash=null；軟體p=0／deterministic fixture樣本另記 `suite_execution.json`。

發布前 **344 passed（342.44秒）**、五份compact full replay全部通過（285.787秒），五份padded geometry-only replay另列。研究加重播合計15phase／15structural scans，研究route仍2、compile仍10。[驗證帳](verification.json)／[suite log](full_test_log.txt)／[replay log](verification_log.txt)／[snapshot](snapshot.json)。既有軟體549sample calls／17,812份p=0或確定性probe樣本／0 stochastic-noise samples獨立分帳，不冒充研究 **0 new shots** 以外的noisy pilot。
