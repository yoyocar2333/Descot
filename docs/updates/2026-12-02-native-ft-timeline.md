# 12/02完整公開hs4已接原生排程與可重播FT時間軸

本輪完成一個實作增量：**同一完整公開來源的原生CX群組，接上實際TQEC事件／X-Z牆型／存活期時間軸。** 全部32操作（20H、4X、4CX、4量測）、4原始輸出與DAG保留；原driver／enumeration-SA／criticality／path primitives沿用，沒有L-turn預設權重或新reward。

原生2個SCMR slots，實際為7個H layers、27 template block-z、636 Stim TICK／637 emitted moments。每個H stage70 moments、CX stage63 moments、末端共同讀出21 moments，不能拿routing slots直接換QEC cycles。20個logical H對上實際牆型交換及temporal-H pipes，4個data全程存活2548patch·moments、logical protected idle560patch·moments；全部graph、28份編譯slice、中間sites／ancilla reservations保留。

原生raw paths與orientation-correct canonical backend paths分開記錄，完整聯集envelopes同board／避開live data／互不重疊，原生並行群組不裁切、不偷偷序列化。因此完成的是受限同來源銜接，下一步接原生orientation／position state與實際path，才進入time-aware政策與公平預算比較。Logical H不是identity patch rotation，bend不是rotation；τ／QEC／ns與尚未實作movement成本維持null。

Python3.12.14及固定依賴已核對。**282項既有回歸通過（290.72秒），本輪10項測試通過（0.82秒），合計292項覆蓋。** 16種signed inputs的全部原始輸出、3676個detector flows及4個末端physical faults通過；ideal精確對上原完整Z rank4／4conjugate-X generators／distance3資格電路。Signed flow API使用內部隨機檢查，其文件界為每call2^-256 false accept；不把它說成噪聲錯誤率或無條件確定性證明。

完整raw ZIP含40檔案，SHA256=`bcbd84a5a6714dda870dd77b1582cad426a14e741ba18dd29c9a4544beb9831f`、87950bytes；獨立重播核對所有hash、原生DAG與路徑、完整graph／walls／slice／存活期及原輸出。快replay用一次baseline flow加標準F2 Pauli差分追蹤8probe，零新routing／physical compile／shots；較慢的20-call完整重播入口亦保留。這只是驗證工具，不聲稱新的Pauli傳播或排程方法。

前次12/01未提交工作區已被維護清理，沒有找到對應備份。本輪是新程式／profile-v2／run，**1次新routing、1次physical compilation、0new noisy compilations、0 new shots，μ=0**。前次已知2route／2compile歷史帳保留，未重造其raw／hash／elapsed。原生schedule及ideal hash再次相同，並不等於恢復前次快照。

原生routing wall約0.001059秒，scorer約0.000003523秒（內含），lowering0.04584秒，physical compile21.0353秒，timeline validation0.03854秒；20-call完整flow資格驗證另耗822.1952秒，與舊回歸部分重疊，不能混到scheduler編譯效能或說成同CPU優勢。所有精確值分帳保存。新counts／CI／noisy／DEM hashes=null，沒有decoded any-error或FT makespan改善主張。

[完整實作、時間模型、原碼／文獻差異與圖](../NATIVE_FT_TIMELINE_2026-12-02_ZH.md) · [結果、SHA、tests及重播入口](../../results/native_ft_timeline_2026-12-02/README_ZH.md) · [raw ZIP](../../archives/native_ft_timeline_2026-12-02.zip)。已交簡報與全部凍結結果、無cap基準／原方法對照、完整benchmark／含T支援分母及held-out門檻保留。
