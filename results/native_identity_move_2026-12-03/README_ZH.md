# 完整來源中的 backend I-transfer／hold 對照

[完整說明與判定](../../docs/NATIVE_IDENTITY_MOVE_2026-12-03_ZH.md) · [adapter](../../native_identity_move.py) · [freeze／執行／重播 CLI](../../run_native_identity_move.py)。原生 source／mapping／paths 沿用固定 `native_port_state_2026-12-02` raw；本輪不重新搜尋或路由。

固定同一完整公開 hs4、11×11 backend board、四個 data、全部 32 操作與 4 原輸出。來源 unitary 後、共同 terminal readout 前，插入三 block-z 的 memory hold 或 q0 `(0,0)→(0,1)` pure I-transfer；其餘 data 一直存活。五個完整 basis 各做兩個模式，是**一個已看過的 development 家族**。不等於 identity rotation、CNOT+free-move 或新的 online scheduler。

- [protocol](protocol.json)／[freeze](freeze.json)：122 份程式／tests／lock、backend／source／plan／原路徑、全部 graph／basis、停止規則及兩個舊批次每份檔案 hash。
- [summary](summary.json)／[timing](timing.json)／[journal](journal.jsonl)：完整結果、各階段計時及 compile／exact reuse 呼叫分帳。
- [artifact hashes](artifact_hashes.json)：完整 ideal／meta／31 個 emitted slices／timeline／qualification／distance／signature-class catalogue。
- [第一次停止封存](../../archives/native_identity_move_attempt1_2026-12-03.zip)：原始 protocol、122 份 runtime、兩個完整 compile／71 份 raw、journal／traceback。目的地曾作 ancilla 量測造成 v1 驗證器綁定不唯一；v2 只修正 final emitted epoch 綁定，原兩份 circuits／slices 逐 byte 重用，不換 graph 或 seed。
- [第二批中斷封存](../../archives/native_identity_move_attempt2_2026-12-03.zip)：8 件完成／9 件編譯，最後一個資格呼叫完成未知；原122份 runtime、330份 raw、journal 保留。v3 重用9個 compiles／8份資格，只新做1 compile／2資格／2 scans，全輪合計10次新 compile；原失敗與未知呼叫分帳。
- [hold raw](../../archives/native_identity_move_hold_2026-12-03.zip)／[move raw](../../archives/native_identity_move_move_2026-12-03.zip)：各185檔、共370；[archive info](archive_info.json)、[time profile](time_profile.json)、[execution accounting](execution_accounting.json)、[舊成果保留檢查](preservation.json)。

十件完整 circuits 均通過來源／相位／位置 probe 與宣告故障集合距離3；hold／move 都699TICK／700moments／618sites。原636TICK基準保留，沒有makespan改善。這是受限末端I-transfer資格，不是移動後下一個來源gate或online政策支援。

發布檢查：**320 tests passed**，10件獨立replay全部通過，25archives／3322檔還原核對一致。見[verification](verification.json)、[完整test log](full_test_log.txt)、[獨立重播log](verification_log.txt)、[suite elapsed](suite_execution.json)、[replay elapsed](replay_execution.json)、[snapshot](snapshot.json)。全輪含重播21次完成structural scans；1個v1 full qualification拒絕及1個中斷未知呼叫均保留。兩項validation在主計時結束後並行，不納入方法效能。

Cold checkout 先安裝 Python3.12.14／原固定 lock，還原各 hash-verified archives，再重播：

```bash
.venv/bin/python restore_results.py
.venv/bin/python run_native_identity_move.py verify
.venv/bin/python -m pytest tests/test_native_identity_move.py -q
```

`verify` 會核對全部 frozen code／backend／舊批次／raw hashes，重建完整 graph／timeline，重做五組×兩模式的 full-source／signed flow／位置 probe 及 fault certificates，**0 新 route／physical compile／noise／DEM／sampler／shots**。內含 10 次 signed-baseline flow calls 及 10 次 deterministic structural scans，與 Monte Carlo shots 分開。

需要重播續接設計（一個新 compile、九個 immutable reuse、兩個新資格／scans、八個資格 reuse）時，必須用新目錄：

```bash
.venv/bin/python run_native_identity_move.py prepare --output results/native_identity_move_reproduction
.venv/bin/python run_native_identity_move.py run --output results/native_identity_move_reproduction
```

這條 CLI 明列九份 exact physical reuse 及八份完整資格 reuse，**不冒充十次新 compile**。第一／二批未持久化的9個純 compile `perf_counter` 值無法恢復；其 journal 區間含 I/O，與第三批新 compile 的19.2912秒分開，不能拿 reuse 的0當成原成本。不可覆蓋已凍結結果，也不自動更換 geometry／basis／fault support。SCMR／H layers／block-z／Stim TICK／moments 分列；τ／QEC rounds／ns 仍 null。距離證書僅對宣告 basis／局部故障集合成立；不估 decoded-error、counts 或 CI。μ=0，**0 new shots**。
