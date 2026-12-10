# 完整TA事件圖與按需供應的critical-path證書

本輪新增可執行的事件圖驗證器，直接重用原wisq97c12a5的`executable_subset`和現有TA clock，逐Commit重建五份完整已存source plans。所有source／classical依賴、cold magic準備／消耗、原XZ／位置、完整data lifetime與中間租用保留；兩個原作者plan的全部37＋37個已存候選也在相同state驗證footprint合法。禁止routing／搜尋函式呼叫，沒有新path、selector、compile或取樣。

| 完整原作者source的描述性edge放鬆 | native | stopped selector |
|---|---:|---:|
| 只保留完整source DAG與已知真實macro spans | 72 | 70 |
| 加實際magic供應／消耗 | 78 | 76 |
| 加已發生demand-readiness規則 | **120** | **122** |
| 加全部已存tile租用次序 | **120** | **122** |

五份事件圖全部actor的計算start精確對上，無已知start-time錨點或未解釋gap；另三份完整qec_en／S† Compact／S† SquareSparse分別33／96／96。這些是事後policy／固定path的證書與描述性放鬆值，**不是新候選、事前可用scorer或普遍硬體下界**。

第一個同池選擇在time12把較短T(q0)先做完，卻留下下一front的q2 span11，原native q2為9，首個CX匯合從23延至25。time14的selector實際上已避免另一已存R1 order的31，故此證據是兩條完整decision trajectories加局部fork，不把全部差異誤歸因單一決策。幾何已影響候選／分配／span；不能因lease edges未再拉長此兩案critical path就說空間可忽略。

採納完整供應重播、事件DAG與critical-path證書；原time-bound selector維持停止，不新增seed／layout／權重／L-turn救結果。單補未來path長度仍不足以正確排序本對；有事前供應就緒／相依匯合預測及額外CPU帳才另凍結修訂，否則停止此候選。含T physical／必要原方法同CPU／家族held-out門檻保留，μ0。新compile time為null（沒有重編），獨立event replay／graph分析耗時存summary，舊compile計時不覆寫。

455項完整測試一次通過（326.75s），含10項新增契約；原177項pool快照、135項runtime、TA／peer快照均未變。**0新mapping、0新routing、0新compile、0 MC／decode、0 new shots**。全部已見來源僅development；原TA3／3、QASMBench TA2／7、physical3／10和所有拒絕分母不變。同學／showcase／舊簡報與所有凍結code/raw保留；測試與舊快照完整性見[集中結果入口](../../results/ta_event_graph_2026-12-11/README_ZH.md)。
