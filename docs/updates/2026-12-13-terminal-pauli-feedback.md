# 2026-12-13：完整終端回授接上原生量子時間軸

本輪新增完整`qec_sm_n5`終端Pauli回授adapter，沿用原DASCOT的driver／enumeration-SA／R1／path及既有兩patch，沒有新reward。保留11原指令→14事件、三個register-equality條件式X、五次量測與全部5outputs；量子component＋明確controller＋來源對應才是完整程式。沒有將含feedback的原source抽成CX kernel後冒充完整應用。

| 量 | 實測與範圍 |
|---|---|
| 量子component時間 | 4 SCMR slots／12 block-z／272 Stim TICK／273 emitted moments／0 H layers |
| 完整hybrid time step | null，尚無classical hardware latency契約 |
| 原來源warm compile stage sum | 23.198579140s，physical compile23.172129205s；routing／scorer／lowering／qualification另列 |
| 完整語義 | 32個32×32 POVM effects全部零誤差，適用任意輸入density matrix；完整32輸出bijection的1024對any-error事件等價 |
| 編碼資格 | Z/X兩個完整component cases，各1338座標／3436detectors／5observables，十個signed source generators通過 |
| 宣告故障集 | 每份1,285,472 channels窮舉、exact distance3，全部五個observables各有weight3 witness；不含controller硬體faults |

Pauli frame／readout deferral已有先例，本輪重讀Paler2014精確版本，與DASCOT／O3LS／Litinski／Hamada的重疊、artifact與未完成處集中在結果README。可靠classical controller不代表零延遲；不宣稱縮時、decoded-error改善、一般conditional cube或T注入已支持。來源四個CX相依，沒有競爭排程，不在此調seed／L-turn／reward。既有局部selector120／122／124的停止結果保留。

原hs4 unit-time hash重現，新原碼／patch-off全paths／counts／RNG一致；state-on同4slots。完整data lifetime／756protected-idle-patch-moments與中間ancilla reservations皆可由raw重播。研究4routes（含舊hash control）／2physical compiles／2靜態distance scans；0新mapping、0 MC／decode／DEM、**0 new shots**，μ0，noise／decoder／counts／CI／noisy／DEM hashes null。

完整474tests通過一次（306.53s，含12新測試）；只讀reader重播全部事件／POVM／generators／輸出與保存fault catalog，不新route／compile／scan。初次未限路徑pytest因封存同名測試有10collection errors，原log保留；正式tests/入口全過，沒有改封存檔案。原238個snapshot hash逐byte不變；新code/raw集中一個結果目錄，三個導航入口更新。同學分支、已交簡報與舊raw不動。

舊physical profile3／10、QASMBench TA2／7分母不改寫；本次terminal-Pauli hybrid extension1／10獨立列，完整latency門檻尚未通過，不做union physical升格。已看過來源只作development，held-out sealed。下一步先補必要完整protocol／controller timing或gate backend，再做原定相同資源／預算的完整公開makespan比較。

[實作、原碼diff、完整證據、hash／計時與重播](../../results/native_terminal_feedback_2026-12-13/README_ZH.md)
