# 11/30報告後：容錯時間模型與原生程式方向

依教授手寫、使用者補充第4頁「非tolerant QC」，以及助教要求time step／X-Z邊界與原碼修改，更新[研究主線](../POST_REPORT_DIRECTION_2026-11-30_ZH.md)、AGENTS、README及[例行研究指令](../RESEARCH_TASK_PROMPT_2026-11-30_ZH.md)。報告已結束，沒有修改簡報；原始結果、組員修改及歷史停止判定保留。

主問題改為：**在原生DASCOT、固定空間／資源與編譯預算下，以有協議依據的patch方向及操作時間降低完整容錯執行makespan。** 先重現原生模式，再建立同一完整來源的容錯操作／時間軸，最後才改reward與比較。普通邏輯電路仍是合法輸入，但其圖本身不是編碼後的容錯實作；目前3_17_13的36個來源操作及31個SCMR路由gate不等於完整physical lowering。

## 原文、原碼與數值證據

- 固定DASCOT arXiv2311.18042v3，核對§2.1／§3／§4.3；原本就使用time step並約束CNOT端口方向。不是只需改step標籤，也不能把既有端口規則當成新增方法。
- 使用者的patch圖對應O3LS arXiv2604.15099v1 Fig.3；所示rotation流程累積3個模型時間單位。以Litinski arXiv1808.02892v3 rules／Fig.10／AppendixA核對：模型時間單位與d個code cycles只有約略、leading-order對應，0模型成本不保證0物理時間。
- Wisq revision `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`的原生`route_gate`已有固定方向端口。L-turn為路徑幾何，patch rotation為data patch狀態變化；先記錄診斷，沒有採納任意每彎懲罰。
- 新增[可重播數值說明](../../explain_report_scores.py)，抽取原作者純criticality函式，對照原封存ZIP、同一狀態及相同16個候選orders。當前兩選擇皆`10+10+6×9=74`；下一front分別`5×9+2×8=61`與`6×9+8=62`，合計135／136；既有完整抽象time steps為16／15。完整gate IDs、路徑bend定義及來源hash在[raw JSON](../../results/post_report_feedback_2026-11-30/score_decomposition.json)。
- 當前full-contact paths的bend總數為28／26，包含兩個data端點；只是靜態診斷，未推論rotation數、容錯時間或解碼收益。既有Author+Two弱訊號與Two48／公開順序搜尋成果的原範圍保留。

## 實際驗證與執行量

在Python3.12.14執行`python explain_report_scores.py`通過：作者revision／未變更source／file SHA、封存ZIP SHA、共同prefix／16 orders、原始gate IDs／分數、criticality-first successor次序及path adjacency皆通過。相同輸出再執行仍一致。本次只有stdlib靜態重播，不更動scheduler或第三方程式，因此未把先前完整suite測試數當本次新測試數。

**0新routing executions、0 physical compilations、0 new shots；counts／CI及ideal／noisy／DEM hashes不適用（null），μ=0。** 沒有新增time-aware scheduler、FT lowering或效能實驗。環境、來源與primary-source閱讀紀錄在[可追溯清單](../../results/post_report_feedback_2026-11-30/source_review.json)；重播命令見[結果README](../../results/post_report_feedback_2026-11-30/README_ZH.md)。

下一個可執行增量：在隔離的pinned作者working copy加入**不改決策的原生trace**，先比對既有Author完整schedule hashes，產生小diff；再固定一個完整公開來源的方向／事件／中間footprint時間模型。原定完整benchmark與方法比較保留，未見評估先凍結設計，不能以新seed、刪gate、限制並行或任意L-turn權重製造效果。讀出／DEM線保留封存，例行工作不再自動擴張該線。
