# 同學 T-gate 內容：兩份幾何／距離證書可採納，注入語意待補

依使用者提供固定peer commit9e2e9a0de9782477860b66b6e8eed539fea8edef，找到實際巢狀腳本與16份artifacts／visuals。原腳本不改geometry，使用主線Python3.12.16、固定依賴／TQEC50fa221、Stim1.16.0、FIXED_BULK、k1重編譯兩案；Stim raw逐byte相同。主線certify重現所有證書欄位與gzip完整signature catalogs：62／90TICK、109qubit indices、192／224detectors、各1observable、30990／41801faults、declared-set distance3。兩份原hash與peer報數全吻合。

**部分採納：**保留可編譯的穩定子lattice-surgery幾何、visuals與指定局部fault-set證書；報告已有可直接使用的成果段落。完整T注入／條件式S結論待補：magic_prep只是一般XZZ cube的label，ZX phase全0，無任意data ports／外部magic resource；兩圖無conditional cubes／rec-controlled ops，boolean只在compile前選圖，第二份新增的是Hadamard pipe/H而非S／S†／Y基底操作。現有certifier明寫no magic states且限固定Clifford域，單observable d3不證明任意輸入T channel／factory錯誤或全輸出decoded表現。

下一個可驗收增量需指定|A>／供應與fault假設、arbitrary-input/output或完整process contract、注入parity／rec IDs與兩outcome之Kraus作用，以及真正S或對所有後續gates/readout成立的Clifford-frame校正，再做其完整故障資格。獨立12項小矩陣branch/reference checks只是已知期望spec，不冒充peer-T驗證成功。不直接mergepeer／提高主線physical3／10或TA2／7，不改TA成本／舊runtime／raw／同學／showcase／已交簡報。

本輪2physical重編譯／2主certificate scans；只讀獨立重播另2scans，總4deterministic scans。0routing／MC／decode、**0 new shots**，μ0；5項新契約與完整439項回歸一次通過（307.07s），舊135 runtime／TA snapshots檢查通過；詳細見review檢查總帳。全部支持與未確認部分、固定runtime來源、主線原碼SHA、原文版本、只讀重播與可轉交回饋集中在[審查報告](../../reviews/peer_t_2026-12-09/README_ZH.md)。
