# 五份補件與跨分支報表重建

[更新後判定](../../docs/PEER_XZ_SUPPLEMENTS_2026-12-03_ZH.md)。固定XZ55d85e4＋dev補件eed8107，明示GHZ路徑alias；未修改同學分支。

本輪8個模型全部完成，6組完整表列metrics吻合；Compact的QFT122對119、adder43對44差異保留。Throughput四例全數吻合。原14來源四方JSON／Markdown由原函式逐byte重建；沒有重跑Pure2／MiniFlash或繪圖。**0 native／physical／new shots，μ=0**。

- [protocol](protocol.json)／[freeze](freeze.json)：所有原始source bytes、commit／path／alias、Python／report依賴版本、config及停止規則。
- [source.zip](source.zip)：原XZ程式／數據、五份補件、byte-identical GHZ alias、前次20組證據與completion checker；SHA256逐項保留。
- [summary](summary.json)／[journal](journal.jsonl)／[run log](run_log.txt)：8份完整重播、parsed IDs／依賴／省略量測、兩個差異及報表byte比較。
- [artifacts.zip](artifacts.zip)／[artifact hashes](artifact_hashes.json)：8份完整raw events／snapshots，及原函式重建的JSON／Markdown。
- [零scheduler驗證log](verification_log.txt)、[冷還原log](cold_restore_log.txt)、[preservation](preservation.json)、[snapshot](snapshot.json)。

在Python3.12.16／NumPy2.3.5／Matplotlib3.10.8驗證source及raw、再執行原報表純數據／文字函式，**0新scheduler／compile／shots**：

```bash
MPLBACKEND=Agg python3.12 reviews/xz_supplement_2026-12-03/verify.py
```

會還原自有ignored `materialized_source/`及raw／reports，已存raw／reports若不同則拒絕覆寫。`materialized_source/`是可再生隔離副本，勿在內放使用者修改。全新模型重跑請在此commit的乾淨隔離副本執行`check.py run`（不可先還原raw），不要覆蓋本研究成品。所有參數已凍結；原報表Pure2／MiniFlash欄是既存數據，非本輪新效能證據。
