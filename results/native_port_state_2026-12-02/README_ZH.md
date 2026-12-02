# 原生方向state與actual-native-XY lowering

[完整結果與原碼差異](../../docs/NATIVE_PORT_STATE_2026-12-02_ZH.md) · [方向／路徑圖](../../docs/figures/native_port_state_2026-12-02.png) · [小patch](../../patches/wisq-native-port-state-v1.patch)。本輪接續canonical銜接，新增原生front方向state並原樣lower實際Dijkstra XY路徑，沒有改criticality／SA或新增reward。

完整公開hs4保留32操作與4原始輸出。2份default records除timings外逐欄重現paths、counters、RNG；1份oriented原生route、5份完整ideal編譯（原始Z讀出＋4conjugate-X資格驗證）完成所有basis／signed-input／fault checks。Main仍2slots／7H layers／27block-z／636TICK／637moments，實際618sites；沒有makespan收益或decoded-error改善主張。

**Nominal d=3，verified fault distance=null**。沒有新noise／DEM／decoder／sampling。Identity rotation／movement協議及τ／QEC／ns換算仍null；所有已看過來源僅development。

## 可審查紀錄

- [protocol](protocol.json)、[freeze](freeze.json)：執行前117份runtime檔案hash、source／backend／worktree revisions、完整source與五種qualification boundary basis、seed、停止規則、固定board／mapping／profile。
- [journal](journal.jsonl)：3routes及5compiles的start／complete、5qualification與run完成，不補造呼叫數。
- [default完整reference核對](default_reference_checks.json)、[summary](summary.json)、[分階段timing](timing.json)、[time profile](timing_profile.json)。
- [raw ZIP](../../archives/native_port_state_2026-12-02.zip)：167檔案，包括全source input／DAG、default路徑、oriented routes／states、實際XY／3D lift、plan、compile前凍結、5份ideal／meta／完整graph／event/lifetime／28slices／資格結果。SHA256為`79b9e81be8193b9afdf5808f51ec1c037f95d833742d0a26b89fb6a04227c826`，415098bytes，另見[manifest](../../archives/manifest.json)與[每檔SHA](artifact_hashes.json)。
- [恢復後完整suite](full_test_log.txt)、[恢復後獨立重播](verification_log.txt)、[驗證彙整](verification.json)、[publication snapshot](snapshot.json)。中斷前觀察297項＋artifact1項通過；新logs實際值另列。
- [恢復核對](recovery.json)：原117runtime／167raw／ZIP bytes均保留，沒有重跑research route或physical compile；venv／依賴保留，補回遺失的Python3.12.14直譯器，再核對lock與軟體。舊暫存log缺失明列，不重造原log或elapsed。

## 不新增routing／compile／shots的重播

需要Python3.12.14與原固定依賴；cold setup先restore全部封存raw。

```bash
.venv/bin/python restore_results.py
.venv/bin/python run_native_port_state.py verify
.venv/bin/python -m pytest tests/test_native_port_state.py tests/test_native_port_artifacts.py -q
```

重播五份完整graph／source events／原始compiler slices與ideal／basis／probes。每份僅一次signed baseline flow check，搭配標準F2 Pauli差分；總共5次baseline calls，0newshots。Stim baseline API單call有文件明列的2^-256 false-accept界，不稱無條件確定性證明。

## 全新執行

以下會新增3次研究routing及5次ideal physical compilations。必須使用fresh結果目錄，不能覆蓋快照；本次恢復沒有執行它們：

```bash
.venv/bin/python run_native_port_state.py prepare --output results/native_port_reproduction --worktree ../external/wisq-native-port-reproduction
.venv/bin/python run_native_port_state.py execute --output results/native_port_reproduction
```

prepare從pinned原作者工作區建立隔離worktree，依次套observer／port-state兩個patch。`front_state=None`的原模式保持原固定ports；active oriented profile為完整H/X/CX/terminal-Z domain。完整T／feedback physical lowering拒絕；default含T回歸不當作其FT支援。

原3routes／5ideal compiles與先前已提交FT時間軸1route／1compile分帳。**0 new shots、μ=0**；新counts／CI／noisy／DEM hashes=null。所有舊成果、較好並行候選、canonical參考與無cap基準保留。
