# 完整原作者16-wire來源與原生候選池時間消融

完整`3_17_13`的36原操作與16宣告qubits（含13個spectators）已接通助教TA模型；沒有刪T／T†、補造原本沒有的讀出或只抽kernel。固定原作者11×11／16data／20cold factory sites、一次原mapping與routing seed1，全部source語義／lifetime／footprint保留。

| 方法 | time step | compile wall seconds |
|---|---:|---:|
| 原生criticality＋TA模型 | 120 | 0.025245256 |
| 原生實際試過的同池＋time-bound選擇 | 122 | 0.029818127 |

沿用原driver／enumeration-SA／criticality／Dijkstra與已凍結兩patch，只在原搜尋結束後觀察並可選winner；沒有新routing候選／rollout／L-turn成本／並行cap。兩模式各51個實際trials、各8個front有多個互異候選，第一分歧前綴與pool完全相同：樂觀DAG下界59→51，最後卻120→122。Move72→60、動態租用1142→998 tile·steps，但protected idle1766→1810。**這個下界selector未改善，停止此來源seed／layout／權重救結果。** 採納完整來源與候選池重播能力；下一步須先有實際future factory／資源競爭的可驗證解釋，才值得另凍結修訂。

原3-active控制hash重現；新full16原碼／patch-off完整hash、paths、counts及RNG一致，皆21 SCMR slots。不同資源的舊新控制不作速度比較。新TA兩run是每決策同池score消融，後續state／pool可分歧，共同300s上限不是相同消耗CPU。完整U3⊗I13最大誤差1.78e-15、全事件／資源／lifetime／pool只讀重播通過。445完整測試一次通過（292.00s）；舊135runtime、TA／完整S†／peer快照均不變。

研究1mapping／5native routes／0physical compiles／0MC／decode／**0 new shots**，μ0。TA原目標三來源完整支持3／3，獨立QASMBench集合仍2／7、physical仍3／10；未提升T注入或decoded error主張。已見來源僅development，held-out封存；公平CPU與原方法比較／完整physical T門檻仍保留。不改同學分支、已交簡報或次要封存線。

[原碼差異、文獻版本、設計、raw、hash與重播](../../results/native_time_pool_2026-12-10/README_ZH.md)
