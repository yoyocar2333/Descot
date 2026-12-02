# 原生群組與完整公開hs4的FT時間軸

這是12/02重新實作的新run；12/01遺失的未提交raw沒有恢復或重造。[完整說明與圖](../../docs/NATIVE_FT_TIMELINE_2026-12-02_ZH.md) · [前次環境中斷紀錄](../../docs/updates/2026-12-01-native-ft-timeline-checkpoint-blocked.md)。

本輪完整32操作、4原始輸出；原生2個SCMR slots、7個H layers、27 template block-z、636 Stim TICK／637 emitted moments。Actual graph136cubes／136pipes；20個logical-H牆型交換，4個data全程存活2548patch·moments、logical protected idle560patch·moments。原生groups保留，backend canonical paths分開認證；不冒充任意原生path的FT lowering或identity patch rotation。

## 已保存的證據

- [取執行前凍結protocol](protocol.json)、[freeze](freeze.json)、[journal](journal.jsonl)：完整來源、依賴、113份執行runtime檔案hash、profile、seeds、停止規則、complete observable basis及原碼revision。
- [summary](summary.json)、[獨立timing](timing.json)、[raw檔案SHA256](artifact_hashes.json)。Canonical ideal的SHA為`d7eaa95e6785c8a622ea10f1569a0ceb562ae09bf7e84ffef3ac0a2311f7cef7`；definition為SHA256(str(stim.Circuit).encode())，檔案bytes含newline另列於raw manifest。
- [完整raw ZIP](../../archives/native_ft_timeline_2026-12-02.zip)：input/DAG、原生paths／observer／SCMR ledger、source trace、plan、native/backend envelopes、compile前freeze、完整ideal／meta／graph／events／walls／data/ancilla intervals、28份實際編譯slice、signed inputs／原輸出／fault驗證及精確舊資格重用依據。SHA／bytes見[archive manifest](../../archives/manifest.json)。
- [原282項回歸log](regression_test_log.txt)、[本輪tests](targeted_test_log.txt)、[獨立replay log](verification_log.txt)、[驗證彙整](verification.json)、[publication snapshot](snapshot.json)。軟體回歸內的physical／p=0 checks另計，不當研究shots。
- [獨立replay凍結](replay_protocol.json)：main的113份runtime bytes全部精確對上已提交的`90d12da06107047ce85f5482aee43e1f46816c06`；快replay及其測試在main開始後另凍結，沒有改main已凍結的執行程式。

## 不新增routing／compile／shots的重播

需要Python3.12.14、完整固定依賴及同一pinned wisq。工作區cold setup請先指定精確Python，例如由`uv python find 3.12.14`取得路徑後傳給`TASK_PYTHON`。既有setup現在先restore封存raw再跑tests。

```bash
TASK_PYTHON="$(uv python find 3.12.14)" bash setup.sh
.venv/bin/python restore_results.py
.venv/bin/python verify_native_ft_timeline.py
.venv/bin/python -m pytest tests/test_native_ft_timeline.py tests/test_native_ft_replay.py -q
```

獨立replay核對全部raw／source／profile／依賴／code hashes、原生DAG與paths、完整時間軸及qualified ideal精確相等；一次signed baseline flow檢查，再以已知F2 Clifford Pauli差分追蹤8probe，核對全部detectors、完整observable basis及16種原始輸出。拒絕不支持的gate／noise／feedback。Baseline API有Stim文件明列的單次2^-256 false-accept界，不稱絕對證明；差分傳播是確定性。

保留較慢的逐輸入完整重播：

```bash
.venv/bin/python run_native_ft_timeline.py verify
```

此入口重做20次全detector signed flow驗證，時間明顯高於快replay，但也不重新routing／physical compile／取樣。

## 如需新編譯，必須使用fresh目錄

以下會新增1次routing與1次physical compilation，不能稱為純重播；本次沒有為了展示再跑此命令。

```bash
.venv/bin/python run_native_ft_timeline.py prepare --output results/native_ft_reproduction --worktree ../external/wisq-native-ft-reproduction
.venv/bin/python run_native_ft_timeline.py execute --output results/native_ft_reproduction
```

本輪main：1route、1physical compilation、0new noisy compilations、**0 new shots**、μ=0；counts／CI、新noisy／DEM hashes=null。前次已知2routes／2compiles仍保留在historical accounting，raw不可恢復，不與本輪elapsed／hash混用。沒有FT makespan改善、同CPU優勢、held-out或decoded any-error收益主張。
