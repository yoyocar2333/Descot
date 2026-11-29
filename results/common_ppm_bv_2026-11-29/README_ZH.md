# 完整公開BV共同PPM實體資格化

本目錄保存2026-11-29凍結的完整兩順序實驗。先讀`protocol.json`、`summary.json`及`independent_verification.json`；完整契約與界線見`docs/COMMON_PPM_CONTRACT_2026-11-29_ZH.md`。

16次native physical builds＝兩個完整PPM順序×8 signed inputs，32個physical Pauli讀出fault probes；每份rank2原始讀出、3 data patches、distance3均通過。兩主候選有不同的完整ideal／noisy／DEM hashes，同159sites／65TICK／815qubit·measurement-moments，資源selectors全部平手。原native reference ppm01保留。

完整records與artifacts收入`archives/common_ppm_bv_2026-11-29.zip`並在`archives/manifest.json`登錄，可用`restore_results.py`安全還原。Protocol與code/source/plan／family-split hashes在compile之前凍結，journal逐call記錄，沒有重用cache扣除真實16次編譯。

獨立重播：`/path/to/circls-env/bin/python verify_common_ppm_bv.py`，0重編／0shots。真正重新編譯必須用fresh output，先`run_common_ppm_bv.py --prepare`再`--execute`；原結果不覆寫。

這是完整公開來源的共同PPM/lifetime/placement整合，非同CPU在線方法比較、完整物理idle歸因或校準。Raw v1停止、held-out sealed、μ=0、0new research shots，counts／CI=null；QEC rounds沒有由native measurement moments換算。
