# 完整公開 LPN 已接上原生路徑與五位元隨機讀出

本輪解除完整來源的實際支援門檻：固定QASMBench357b942的 `lpn_n5` 全部16操作（9H／2CX／5measurements）經原生DASCOT actual-XY lowering與完整physical composition通過，包含逆向CX(3,2)、不參與CX的q1／q4、所有paired-H與五個原輸出。原wisq97c12a5 driver／enumeration-SA／criticality／Dijkstra及既有observer／state小patch沿用，default unit-time hash完全重現。沒有新增hs4動作變體。

新增完整original-output parity/frame介面，保留隨機輸出：原應用五位元結果 `[0,0,0,0,0]` 或 `[1,0,1,1,0]` 各1/2。全部32signed inputs ×32joint-output characters共1024exact checks通過；這是intrinsic randomness，不是50%error。已知stabilizer-flow／GF2／Walsh工具作資格驗證，不叫新decoder／新排程。Terminal所有record dependencies保存，classical wall latency仍null，未當0ns。

七組事前固定boundary pairs覆蓋全部10source X/Z generators；僅original_z保持原應用準備／讀出，其餘六份為channel characterization。七份新ideal compiles的完整source／phase／位置probes及各declared correlation basis局部fault-set distance3皆通過，每件890,733channels。原應用correlation rank4與五個完整輸出分開，距離證明不冒充完整decoded-any-error。七案皆SCMR2／Hlayers4／9H pipes／18block-z／426TICK／427moments／575site union／2135data patch·moments／1148protected idle；τ／QEC／nsnull。[完整實際時間圖](../../figures/native_lpn_2026-12-06.svg)直接由raw產生，普通source gate、SCMR與physical clock分開。

**385tests passed**（279.74秒），七案獨立compile-free replay全部通過（213.199秒），另以舊hs4 immutable ideal通過256characters向後檢查。研究合計2native routes（hashcontrol1＋LPN1）／7新ideal compiles／7phase／7structural scans；replay另7phase／7scans／1full-distribution。Routing／scorer／front-state／lowering／graph／compile／phase／distribution／scan分別計時，非同CPU方法比較。182raw檔封存、31archives／4374檔還原一致，前129runtime／30舊archives與全部既有成果保留。

採納此完整backend/readout能力，**不採納LPN作排程收益案例**：兩CX共target而依賴成鏈，無真競爭front。來源已於12/05看過且為GHZ-like，development固定，不增加獨立held-out家族；七basis不算七應用。Active native profile保留原七來源＋LPN共8份分母（完整ideal/readout2/8，frontend3/8），T／feedback等拒絕來源不刪，歷史其他adapter結果不改寫。下一步用新增能力接真正有競爭的完整公開來源／必要gate支援，事前固定family split／資源與公平search-CPU budget，不在singleton來源或hs4上調weights／seeds。

研究 **0 new shots、μ0**；軟體另549calls／17,812p0或確定性樣本／0stochastic-noise samples。Noise／decoder／counts／CI／noisy／DEM hashes=null，reserved held-out維持sealed。沒有新DEM成本／noisy pilot、沒有修改簡報／Appendix或聯絡他人。原DASCOT／O3LS／Hamada及Stim／stabilizer原文精確版本與重疊記錄；Litinski本輪重取失敗不冒充新讀完。

[完整方法／來源／readout代數／時間與原文](../NATIVE_LPN_READOUT_2026-12-06_ZH.md) · [protocol／raw／重播](../../results/native_lpn_2026-12-06/README_ZH.md)
