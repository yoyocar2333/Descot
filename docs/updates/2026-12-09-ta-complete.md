# 原生助教成本表：完整公開 S† 來源與96-step停止門檻

本輪沿用現有DASCOT driver／enumeration-SA／criticality／Dijkstra、TA v1成本表／17行patch與event model，沒有重寫搜尋器。固定QASMBench357b942完整error_correctiond3_n5（119操作／5輸出），Compact／SquareSparse原凍結layout／mapping、seed1與6次總route預算在執行前固定。

兩案皆96 TA time steps，compile暖載入wall分別0.028715925s／0.022461796s；原碼與patch關閉控制都重現舊完整hash／paths／counts／RNG。49CX／62H／2S†／identity／5measure全部保留，2S†各1step可與其他qubit CX重疊，兩個CX原並行pair保留。每案480data patch·steps／282protected idle／340ancilla tile·steps，原factory sites無T也不挪作額外routing空間。

完整原source與按事件順序重建的logical Clifford channel的10個signed X/Z generators精確一致；保留原c0..c4對應，32個joint字符與32個原輸出機率全部計算，16個偶數parity字串各1/16，其餘0。這是理想完整隨機輸出，不是decoded-error／physical coded circuit；physical ideal／noisy／DEM hashes仍null。

**兩案均達同一source／TA profile的DAG下界96、所有feasible原生front均完整選入。依事前規則停止這個來源的seed／權重／L-turn／selector調參。** 採納完整S†來源模型支持與下界判定，不將持平包裝成方法收益或全域protocol最優。下一步為真有資源取捨與時間gap的完整來源，或必要protocol支持，事前固定原生候選與CPU預算；原方法對照與physical／held-out門檻保留。

434完整測試一次通過（312.96s），TA完整來源支持2／原7公開來源，舊physical支持仍3／10。研究6新native routes／0physical compiles／0MC／decode／**0 new shots**，μ0；software tests分帳。原135runtime與TA v1 code/profile/results／組員／showcase／已交簡報保留，舊physical支持仍3／10。新只讀reader不改analysis：前TA快照誤將五個可維護入口也納入current-byte freeze，本輪保留舊manifest／reader原樣，改在其publication36eab53驗證這五份歷史bytes；其餘27 artifacts與135 runtime仍比當前bytes。新snapshot不再凍死導航頁。

[完整資料、測試、原文版本與重播](../../results/ta_complete_2026-12-09/README_ZH.md)
