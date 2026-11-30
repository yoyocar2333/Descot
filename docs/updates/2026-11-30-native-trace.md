# 11/30原生DASCOT trace已接入，三模式84組全部重現

完成[報告後方向](../POST_REPORT_DIRECTION_2026-11-30_ZH.md)第一個實作門檻：**在隔離的pinned wisq原碼直接加15行optional observer**，沿用原driver／enumeration-SA／reward／path primitives。原作者checkout與全部舊結果保持原樣，沒有修改已交簡報。

研究批次252次完整routing：原碼、patch關閉trace、patch開啟trace各84組，全部對上原凍結Author schedule hashes；orders tried、order evaluations、gate-route／score calls與Python／NumPy最終RNG state也相同。14個既有來源／layout設定包含60個公開case／seed、24個已看過合成case／seed，全部是development，未新增獨立家族或held-out結果。

現在可從實際原生driver輸出2,724個觀測slot的ready／remaining／選中gate、完整path、source ID、criticality、端口與佔用。保留7,372筆完整source操作對應（含重複），可直接回答「哪一段沿用、哪一段修改、這個gate何時被排進去」。原碼移除observer新增區塊與optional參數後，整份module AST一致；本輪未改reward或新增試排。

原SCMR unit-time profile的mapped data完整存活與ancilla path佔用已有ledger；**同來源FT方向狀態、中間footprint與操作時間模型是下一個實作門檻**。τ、H layers、block-z、QEC rounds、Stim TICK及rotation／movement conversions皆null。L-turn保留兩種明確幾何定義，只作診斷。Native端口既有約束不冒充新意，magic facilities不冒充已驗證factory production。

Python3.12.14與完整固定依賴已安裝核對；5個新測試及26項相關回歸通過，初次缺少封存record造成的兩個失敗log保留，SHA還原後已解決。**完整suite282項通過（328.81秒）**，獨立raw replay亦通過，見[結果目錄](../../results/native_trace_2026-11-30/README_ZH.md)。研究批次**0 physical compilations、0 new shots、counts／CI及ideal／noisy／DEM hashes=null，μ=0**；既有suite驗證不當研究樣本。

[原碼diff、精確文獻版本與契約](../NATIVE_TRACE_CONTRACT_2026-11-30_ZH.md) · [84組完整index](../../results/native_trace_2026-11-30/index.json) · [逐批summary](../../results/native_trace_2026-11-30/summary.json) · [完整原始ZIP](../../archives/native_trace_2026-11-30.zip)。

下一步只接同來源可驗證FT事件時間軸，再決定一個有機制依據的原生time-aware改動；保留原無cap、更好並行候選、全部原方法對照、完整公開來源及含T支援分母。沒有新增DEM成本、noisy pilot或Adaptive Lookahead調參。
