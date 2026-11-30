# 教授／助教回饋的數值與原碼重播

此目錄只有2026-11-30方向釐清的靜態證據。沒有新routing、容錯編譯或Monte Carlo結果；**0 new shots**。`held_random24...`是歷史檔名，本次資料全部作development解釋，沒有未見評估宣稱。

- `score_decomposition.json`：原生criticality分數逐gate分解、相同16候選證明、完整封存time steps及明確定義的幾何bend診斷。
- `source_review.json`：精確文獻版本／閱讀範圍、來源／輸出hash、Python版本、執行量及未驗證事項。
- [方向與判定](../../docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md)；[本次更新](../../docs/updates/2026-11-30-post-report-direction.md)。

從repository根目錄、Python3.12執行。此重播只使用stdlib，不需要啟動quantum backend；原實驗依賴仍由`requirements-lock.txt`固定。

```bash
git clone https://github.com/qqq-wisc/wisq ../external/wisq
git -C ../external/wisq checkout --detach 97c12a5e22cf16e37288c60a0a5735c58c6fe8ca
python3.12 explain_report_scores.py
```

若既有wisq位於上述路徑，只需確認revision與source乾淨，不另覆蓋工作。腳本核對原作者檔案及封存ZIP的SHA；若重播結果與已存在JSON不同則拒絕覆寫。`python -O`會停用assert，不可用於此驗證。

預期分數為74／74、下一front61／62，R2=135／136，原SCMR time steps16／15。Bend28／26包含data接點，不是patch rotation數。所有未建立的物理時間／QEC／Stim轉換維持null；本次沒有錯誤率counts或CI。
