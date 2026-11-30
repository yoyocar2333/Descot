# 原生observer等價性：84組×三模式

原DASCOT固定wisq版本加15行optional observer，實際252次研究routing executions。原碼／patch關閉／patch開啟各84/84對上舊Author完整schedule hashes，搜尋工作量與最終RNG state相同。保存2,724個觀測slot與7,372筆完整source操作對應（含來源在seed／layout間的重複）。**0 new shots；0研究physical compilations，μ=0。**

Python3.12.14／固定依賴；相關26項及完整282項測試通過（完整套件328.81秒）。既有套件中的physical／無噪聲抽樣檢查是軟體回歸，沒有新增研究Monte Carlo／decoded-error比較。

- [完整契約、原碼差異與時間單位](../../docs/NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md)
- `protocol.json`／`freeze.json`：執行前固定程式、patch、全部依賴、舊archive、來源／seeds與三模式。protocol修改會被拒絕。
- `index.json`／`summary.json`：全部84組及raw-record hashes；沒有只保留成功案例。
- `journal.jsonl`：252對start／complete。
- `test_log.txt`／`full_test_log.txt`／`verification.json`：本次實際檢查與測試；`pre_restore_test_log.txt`保留缺少還原資料的第一次回歸失敗。
- 原始紀錄在[ZIP](../../archives/native_trace_2026-11-30.zip)，SHA登記於`archives/manifest.json`。含三模式全部paths、原source program／DAG、逐slot狀態、mapped data lifetime、native端口、幾何診斷及獨立scorer／routing計時；不是FT電路快照。

## 不重跑routing的完整核對

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
# 原作者checkout應在../external/wisq，固定revision見setup.sh。
.venv/bin/python verify_native_trace.py
```

Verifier直接讀ZIP，不需要修改／還原本輪raw records，也不要求原先patched working copy仍存在。預期84組、三模式、252完成紀錄、2724slots與7372source occurrences一致。它只核對記錄，**0新routing executions、0 new shots**。

## 全新目錄重跑

```bash
.venv/bin/python run_native_trace.py --output results_fresh/native_trace --worktree ../external/wisq-native-trace-fresh --prepare
.venv/bin/python run_native_trace.py --output results_fresh/native_trace --execute
```

Python須與凍結參考一致為3.12.14。保留舊結果與dirty作者checkout；prepare不覆蓋既有output／worktree。execute序列執行三模式，不同時跑其他研究計時工作。`verify_native_trace.py`預設核對本次已發佈的固定結果；新重跑的逐組hash仍在execute內核對舊參考。

本輪唯一時間profile是原SCMR unit slots。未驗證的τ、QEC rounds、Stim TICK及rotation／movement數皆null。L-turn不是rotation。新同來源FT事件模型與效能實驗尚未完成；不能以本輪原生整合宣稱FT makespan或decoded-error改善。
