# 原生actual-XY的局部故障距離證書

[完整繁中說明](../../docs/NATIVE_FAULT_DISTANCE_2026-12-03_ZH.md) · [核心程式](../../native_fault_distance.py) · [CLI](../../run_native_fault_distance.py)。本輪沒有改原生routing或physical circuits。

五份既有完整hs4 qualification circuits各涵蓋4 observables、3672 detectors、1,370,956個局部fault channels。完整single／pair signature分析排除weight1／2未偵測邏輯翻轉，全部4 observables各有獨立forward-replayed weight3 witness，故**本故障集合及basis下距離=3**。不代表任意fault模型／任意輸入通用FT定理，也不等於decoder失敗率。

- [protocol](protocol.json)／[freeze](freeze.json)：119份程式／tests／lock hashes、原source／plan／time-profile／5份ideal hashes與停止規則。
- [fault support](fault_support.json)：所有gate／prep Pauli、15種兩qubitPauli、M/MX report flips、所有TICK-site Pauli；無probabilities。
- [summary](summary.json)／[timing](timing.json)／[journal](journal.jsonl)：五份完整結果、上界witness、獨立checks、實際elapsed與呼叫帳。
- [raw archive](../../archives/native_fault_distance_2026-12-03.zip)／[artifact hashes](artifact_hashes.json)：五份result與五份gzip signature-class catalog。保留每一class、multiplicity及代表location；全部locations由固定ideal再生。
- [attempt history](attempt_history.json)／[attempt1 raw aliases](attempt1/raw_aliases.json)／[attempt2 aliases](attempt2/raw_aliases.json)：保存JSON tuple/list修正及bulk-disjoint輸入guard前的兩個frozen開發批次。三批summary與全部raw逐byte相同，payload以hash共用；原26次研究掃描分帳，不刪原紀錄。
- [verification](verification.json)、[完整suite log](full_test_log.txt)、[獨立replay log](verification_log.txt)、[publication snapshot](snapshot.json)。

Cold checkout需要Python3.12.14、原requirements-lock及restore既有archives。以下verify**新增5次deterministic structural scans**，但0route／compile／noise／DEM／sampler／shots：

```bash
.venv/bin/python restore_results.py
.venv/bin/python run_native_fault_distance.py verify
.venv/bin/python -m pytest tests/test_native_fault_distance.py -q
```

全新main執行須fresh目錄，不覆蓋：

```bash
.venv/bin/python run_native_fault_distance.py prepare --output results/native_fault_distance_reproduction
.venv/bin/python run_native_fault_distance.py run --output results/native_fault_distance_reproduction
.venv/bin/python run_native_fault_distance.py verify --output results/native_fault_distance_reproduction
```

原始32操作／4輸出與five ideal files來自已固定`native_port_state_2026-12-02` raw ZIP；未重新compile。SCMR2slots／H7layers／27block-z／636TICK／637moments不變，τ／QEC／ns與identity rotation／movement仍null；未宣稱makespan改善。**0 new shots、μ=0**，counts／CI／新noisy／DEM hashes=null。
