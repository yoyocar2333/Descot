# 移動後的原生 routing 與完整來源操作已銜接

本輪在完整公開hs4的兩個原生fronts之間加入事前固定的 q0 `(0,0)→(1,0)` pure-I transfer；既有native小patch不變，更新mapping進入原DASCOT occupied-face removal／端點選擇／enumeration-SA／criticality／Dijkstra，後續原始CX與H在新位置執行，32來源操作／4原始輸出全部保留。原unit-time schedule hash重現，兩組各兩個parallel CX不拆，沒有cap、serial fallback或seed救結果。

五份完整basis circuits的來源／相位／16組input signs／四個位置probes，以及宣告局部fault support距離3均通過，每件1,436,863通道。完整data／ancilla trajectories、all cubes／pipes、31 emitted slices與實際時間帳保留；SCMR2／H layers7／logical-H pipes20不變，30block-z／699TICK／700moments／587-site union／2800data patch·moments／749protected idle。原無移動636TICK／618-site基準較好且保留，沒有makespan改善；site union不是硬體容量節省。

CX20少一個native ancilla face，其餘paths相同；四條contact-bends都2→2，沒有L-turn成本訊號。此來源兩個CXfronts已達same-qubit DAG下界，固定3block-z stage不隨路徑少一格縮時；額外移動無成本抵銷機制，停止在hs4調weights／L-turn／新seeds。採納動態位置／事件介面，未採納此固定移動作較好排程。不是movement selector、新協議、同CPU優越性或decoded-error結論。

全輪2新native routes／5unique ideal compiles／5phase／5structural scans。v1漏接QUBIT_COORDS而時間帳拒絕；125份舊runtime、一份compile及原raw／journal／failure封存，v2只修帳與回歸測試，exact reuse兩route與一compile。其餘四compile／五資格完成，同graphs／paths／seed／basis／fault support。各階段elapsed立即fsync，routing含front-state成本，scorer／lowering／physical compile／timeline／phase／distance分列；reuse compile秒數null且原17.828149秒保留。不是拿evaluation units當CPU。

Python3.12.16與59個固定依賴／TQEC commit核對；舊3.12.14紀錄不改。**328 tests passed（275.86秒）**、五份獨立重播全通過（239.400秒）；重播另加5phase／5structural scans，0新route／compile。27archives／3681檔還原一致，122份舊frozen runtime／25舊archives與組員工作區保留。研究 **0 new shots**、μ0，noise／decoder／counts／CI／noisy hash／DEM hash=null。既有軟體fixture另有17,812份p=0／確定性樣本，549sample calls、0 stochastic-noise shots，與研究取樣分開。

原文重新讀DASCOT2311.18042v3、O3LS2604.15099v1、Litinski1808.02892v3、Hamada2401.15829v6相關章節，固定wisq97c12a5／TQEC50fa221。已有方向／移動／time-aware／lookahead先例，未聲稱新穎性或完成其artifact效能重現。

下一門檻：完整backend支援且原native front有真競爭的公開來源、按家族固定development／held-out，保留原無移動／uncapped／更好並行候選，再凍結公平search／CPU預算與同pool消融。若現支援域無可抵銷成本來源，補有實作依據的完整操作支援，不救此例權重。一般movement／identity rotation／T／feedback／magic-state／τ／QEC／ns仍待完成；secondary DEM／noisy線封存，不修改簡報或Appendix、不聯絡他人。

[完整方法／時間資源表／原文](../NATIVE_MOVING_FRONT_2026-12-04_ZH.md) · [protocol／raw／停止紀錄／計時／重播入口](../../results/native_moving_front_2026-12-04/README_ZH.md)。
