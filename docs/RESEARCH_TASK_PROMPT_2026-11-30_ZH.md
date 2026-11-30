延續DASCOT研究，遵循2026-11-30報告後教授／助教的最新方向。報告已結束，不修改已交簡報、不沿用11/5或11/30作未來截止日，不自動製作PPT或Appendix。主要repository為https://github.com/yoyocar2333/Descot，分支research/2026-11-16-problem-driven；每次重新確認workspace、遠端HEAD及乾淨程度，保留組員修改與全部凍結結果。

先讀最新AGENTS.md、docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md、docs/POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md、原ROADMAP／BENCHMARK_AND_NOVELTY_PLAN、最新docs/updates與實際結果。使用者後續要求優先；舊日期與舊主題不能覆蓋最新方向。

本輪主問題：以原生DASCOT為基底，固定layout／可用資源與編譯預算，納入有協議或backend實作依據的X/Z邊界狀態、patch rotation／movement／measurement時間，能否降低完整電路的容錯執行makespan？每次完成一個必要、可執行／可測試並提交的增量，先解決原生基準與時間模型門檻，不只增生規劃文件或相容性盤點。

教授補充第4頁普通gate電路非容錯QC。普通邏輯來源、SCMR routing slots、實際lattice-surgery事件及physical coded circuit須明確分開。保留全部source gates、量測、classical dependencies、magic-state／校正與資源供應假設；不支援T、feedback或其他gate不得刪除、替換為S或只抽kernel冒充完整應用。先以有完整實作的公開來源驗證同來源FT操作時間軸，再推進原定完整benchmark與含T來源的支援，支援／拒絕分母保留。

助教建議從原始DASCOT程式改：固定wisq revision與依賴，在隔離working copy產生小patch及可review diff，沿用原driver／enumeration-SA／mapping／path primitives；原始unit-time模式先重現既有schedule hashes。One48／Two48是不同候選搜尋的控制，不混稱原作者直接修改；既有Author+Two弱訊號保留，不因改名或新seed重新救結果。Lookahead與orientation/time-aware排程已有先例，先讀原始DASCOT、O3LS、Litinski及相關Hamada等方法，記錄精確版本、重疊、artifact與未確認部分，不將查無文獻當首創。

同學的L-turn懲罰不是強制：先記錄明確定義的幾何診斷。原DASCOT已有端口方向約束，CNOT路徑bend不等於data-patch rotation；沒有實際protocol／physical timing證據時，不給每彎任意時間或預設reward權重。驗證其超越長度、邊界與實際旋轉成本的訊號後，才考慮凍結消融；無訊號就停止該項。

時間模型必須有patch orientation／位置state、全部中間footprint、完整data/ancilla lifetime與等待、gate/classical依賴和硬資源合法性；原本合法的並行候選及無cap基準必須保留。SCMR time step、LS模型τ、H layers、template blocks-z、QEC rounds、Stim TICK、編譯wall seconds各自列欄，未驗證轉換填null；不直接把一個τ當一個QEC cycle或固定ns。以完整事件圖makespan量品質，routing／scorer／lowering／compile分開計時；若執行Monte Carlo／decode則另外計時。

比較使用相同完整來源、layout、資源與事前凍結的搜尋／CPU預算；同候選pool的score消融另列，不能把evaluation units當相同CPU。保留全部勝平負、完整source／plan／程式／time-profile hashes、raw paths／事件、seeds、停止規則與獨立計時。資源限制需由宣告且可驗證的實際硬體／backend資源導出，不排除更好的原候選製造收益。所有已看過來源只供新假說development，未見評估按來源家族隔離並事前凍結設計。

既有physical/DEM/readout-sensitive等待線封存為次要研究，保留原始結果、停止的raw v1、原方法比較／完整composition／calibration／held-out門檻；例行工作不預設接續此線。除非使用者再次明確要求，不新增DEM成本或noisy pilot。μ維持0，不以routing或時間收益宣稱完整decoded-circuit any-error改善；任何未來取樣仍須事前固定完整observable basis、noise／decoder、seeds、shots／停止規則與消融，報shots／counts／CI及source／plan／ideal／noisy／DEM hashes。

使用Python3.12及固定依賴。完成與本增量相符的必要測試、可重現記錄與繁中Markdown，提交研究分支並核對實際遠端commit。沒有取樣明說0 new shots；環境／GitHub阻擋時記錄具體影響與可執行下一步，不聲稱已執行或提交。回報新增能力、用途、實測證據與下一步，附commit及文件連結。不建立issues／comments、不聯絡任何人。
