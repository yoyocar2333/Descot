# 完整原生 LPN／五個原始輸出的可重現記錄

完整公開來源保留16操作（9H／2CX／5measurements）、五條全程 data lifetime、逆向CX(3,2)及原classical outputs。原生wisq97c12a5 driver／enumeration-SA／criticality／Dijkstra及既有小patch沿用；default hash完全重現。這是完整backend/readout支援，非新排程或公平CPU收益。

[完整方法／原文／採納判定](../../docs/NATIVE_LPN_READOUT_2026-12-06_ZH.md) · [時間圖](../../figures/native_lpn_2026-12-06.svg) · [原始來源／license](../../benchmarks/public_2026-12-06/manifest.json)

- [protocol](protocol.json)／[freeze](freeze.json)：routing前凍結131份runtime／test／lock／patch hashes、source／layout／model／七組bases／完整readout characters／seeds／停止規則；raw `compile_freeze.json` 在compile前凍結完整plan／paths／各graph／correlations。
- [summary](summary.json)／[completed cases](completed_cases.json)：七組basis覆蓋全部10個source X/Z generators；只有original_z是原應用，其他六份為完整channel的boundary資格，不當七個應用。七案均426TICK／427emitted moments／18block-z／575site union，τ／QEC rounds／ns null。
- [182檔 raw ZIP](../../archives/native_lpn_2026-12-06.zip)／[artifact hashes](artifact_hashes.json)：完整input／native/default／plan／routes，七件ideal／meta／slices／timeline／phase／basis-scoped distance／fault signature catalogues。restore後原應用完整讀出證明在 `artifacts/original_z/original_readout.json`：五個輸出的所有32characters ×32signed inputs共1024exact checks；理想輸出00000或10110（按c0..c4），各1/2。
- [readout availability](readout_availability.json)：所有五個source classical outputs的parity-record依賴與frame offsets；records皆after moment427可用，terminal classical latency未校準，device-return seconds=null。
- [journal](journal.jsonl)／[timing](timing.json)：native routing／scorer／front-state／lowering／graph／physical compile／timeline／phase／full distribution／fault scan各別純elapsed持久化；七次compile總101.2304秒。兩次native研究routes＝default control1＋LPN1。七次physical compiles都新做，沒有新noisy／DEM／MC／decode或shots。
- [software log](full_test_log.txt)／[suite accounting](suite_execution.json)：385tests passed；549 sampler calls／17,812 p0或確定性軟體樣本／0 stochastic-noise samples，與研究0shots分帳。
- [獨立重播log](verification_log.txt)／[replay accounting](replay_execution.json)：七案完整source／timeline／phase／declared-distance與原應用distribution全部重播；0新route／compile／shots。
- [舊hs4讀出向後檢查](backward_hs4_readout_check.json)：一份immutable舊ideal、256exact characters；0新route／compile／hs4variant。

每案890,733 local-Pauli fault channels的distance3只限定其declared deterministic correlations，original_z rank4不能替代完整五個輸出的decoded-any-error。LPN兩CX共享target，沒有競爭搜尋；原生兩front均singleton。已見來源固定development／GHZ-like family關係明列，reserved Qiskit held-out不開封，μ0。

冷啟動：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
.venv/bin/python run_native_lpn.py verify
.venv/bin/python results/native_lpn_2026-12-06/plot_timeline.py
.venv/bin/python results/native_lpn_2026-12-06/derive_readout_ledger.py
```

protocol精確核對Python3.12.16／59pins／TQEC50fa221；其他Python patch版不冒充原環境。已凍結目錄不可覆寫。如要另做全新研究run，先準備乾淨的 `../external/wisq` checkout97c12a5，再以新的output目錄順序執行 `run_native_lpn.py prepare --output ...` 和 `run_native_lpn.py run --output ...`；prepare套用既有小patch，既有WORK會驗證revision／bytes，不能在不同runtime下重用原freeze。verify不需要QASMBench網路、native rerouting或physical recompile。

本輪31archives／4374檔還原一致；舊129runtime／30archives／凍結結果／組員分支／簡報皆保留。研究 **0 new shots**，noise／decoder／noisy／DEM hashes／counts／CI=null，沒有新DEM成本或noisy pilot。
