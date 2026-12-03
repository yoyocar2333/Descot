# XZ-aware同學新版的獨立審查快照

[判定與完整證據](../../docs/PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md)。固定peer55d85e4、主線b514361；不修改peer分支，不merge其scheduler。

Python3.12.16／stdlib only。本輪30次模型重播：現有10來源×Compact／Throughput／目前Pure2同compact。前兩組20／20表列metrics重現；兩個目前Pure2回傳值未完成parsed DAG，完整保留。4次較早cat探索另計。**0 native DASCOT／physical compile／new shots，μ=0**，沒有新的noise／DEM／decoder。

- [protocol](protocol.json)／[freeze](freeze.json)：17個peer來源檔、script、Python版本、config／停止規則／缺失來源固定。
- [source snapshot](source.zip)：原封不動的2個Python模組、10QASM、必要原JSON與handover；每份SHA256在protocol。
- [summary](summary.json)／[journal](journal.jsonl)／[run log](run_log.txt)：30份全部結果、source省略清單、missing／dependency／endpoint診斷、與原表欄位差異。
- [完整raw](model_raw.zip)／[raw hashes](artifact_hashes.json)：全部30份events、snapshots、方向／位置、paths與elapsed；不是只保存成功者。
- [5項測試](test_log.txt)、[零scheduler重播驗證](verification_log.txt)、[publication snapshot](snapshot.json)。原320項physical suite不在本輪重跑範圍。

在乾淨checkout中驗證source及30份raw、重做completion判定，**不重新呼叫scheduler**；會只還原被ignore的`raw/`及`materialized_source/`，不同既存資料會拒絕覆寫：

```bash
python3.12 reviews/xz_tactical_2026-12-03/verify.py
python3.12 -m unittest discover -s reviews/xz_tactical_2026-12-03 -p 'test_*.py' -v
```

重做30次scheduler須在此commit的乾淨、隔離checkout執行`replay.py run`；該checkout不得先還原raw目錄，避免覆寫封存成品。它使用snapshot中的固定peer modules與QASM，所有參數在protocol；elapsed依機器而異，非跨機速度證明。四份未提交QASM（qft_n16／ghz_n20／adder_n28_clifford_t／random_clifford_t_n32）不猜測重建，14來源支援分母保留。報表另外缺`recycle/pure2_missing4.json`，尚不能從乾淨peer checkout完整重建四方報告。
