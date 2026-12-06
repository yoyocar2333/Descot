# 完整 graph-state 的兩份原生幾何：資源改善與時間下界

本輪固定MQT Bench b57dd56 generator(4,degree2,seed1)，完整4H／4CZ／barrier／4readouts全部保留；精確CZ三步展開為12H／4CX／barrier／4readouts，21implementation events連回13原source IDs與全部macro／classical dependencies。原wisq97c12a5 driver／enumeration-SA／criticality／Dijkstra及既有小patch沿用，default unit-time hash重現。

事前固定Author／native升冪／降冪三控制，實際保留兩份互異完整幾何；升冪與Author exact duplicate不算獨立成果。降冪的四CX ancilla路徑面數60→44（−26.67%），middle pair仍並行，總contact bends皆20；同一CX長度17／相同端口但bends4→8，stage仍63moments，故不給L-turn任意時間或預設權重。三者SCMR3／Hlayers7／30block-z／699TICK／700moments，皆達到固定分解／macroDAG／backend時鐘的700critical-path下界。採納完整來源支援與較少資源的幾何參考，停止此4q來源的縮時調參；不是scheduler makespan收益或全域協議最優。

原應用四輸出均勻分布（16字串各1/16），deterministic rank0不代表沒有輸出。v1在correlation finder拒絕空rank時、任何physical compile前停止，146檔runtime／raw／failure保留；確認source＋backend皆rank0後，使用作者既有observables=[] API保留全部physical measurements。Exact reuse原兩次route，另兩控制新做，來源／seed／layout不換。

兩份完整幾何各九boundary cases，覆蓋全部8個source X/Z generators與原始四輸出的256exact characters；八個nonempty basis各局部fault-support距離3通過，原rank0距離null不冒充decoded-any-error。18新ideal compiles／18研究phase／16研究scans，27records中9exact aliases；跨兩批總4新native routes。初次394完整測試＋8exact-replay checks、分段後冷啟動407完整測試通過，27records的獨立exact重播全部通過；phase／structural／distribution及所有計時分帳。1184raw檔與停止capsule／source／plan／profile／ideal hashes封存，old131runtime／31archive entries不變。

四條data完整存活700moments／2800patch·moments，protected idle1372；全部中間footprints／slices與source output record依賴保留。原生board11×11與共同coordinate catalogue固定可核對，不冒充真晶片cap；各candidate及無cap／較好並行版本不刪。τ／QEC／ns／terminal classical wall latency=null。

所有MQT graph-state relatives固定development，reserved Qiskit held-out仍sealed。Active actual-native profile原8＋新source共9分母（完整ideal/readout3／frontend4），舊其他adapter與T／feedback拒絕來源不改寫。下一步先要求來源有backend時間slack／不同合法makespan，或補必要gate支援，再freeze家族／resources／search-CPU budgets；不在已達下界的來源調seed／weights。

研究 **0 new shots、μ0**；兩次軟體suite另35,624 p0／確定性樣本、0stochastic-noise samples。無新noise／DEM成本／pilot，noisy／DEM hashes／counts／CI=null；未修改簡報、未合併組員分支或聯絡任何人。原文版本／已知重疊與未確認artifact清楚記錄。

[完整方法／原文／時間與資源表](../NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [raw／重播](../../results/native_graphstate_2026-12-07/README_ZH.md)
