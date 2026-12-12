# 2026-12-13 後續：完整 CCX 來源接回原生 DASCOT

新增既有公開Simon_n6的完整CCX frontend，原24操作／2CCX／6wires／6outputs不刪減，pinned Qiskit2.5.2標準完整相位CCX定義展開為56事件。每個宏前後只在原3wires放barriers，維持原macro DAG；全source／classical outputs與q5spectator保留，不用CNOT kernel冒充完整來源。

| 主指標 | 實測 |
|---|---:|
| 助教model time step | 138 |
| compile wall seconds | 0.025684197（warm frontend／macro lowering＋原生driver＋TA model／ledger） |
| 原生default projection | 22SCMR slots，original/off全paths／counts／RNG一致；不是相同時間模型的FT比較 |

沿用wisq97c12a5原driver／enumeration-SA／R1／Dijkstra及既有trace＋TApatch；原`ta_cost/`全bytes未改。原生mapping一次包含全部6qubits，固定9×9／16coldfactory／無額外cap，seed1001mapping後凍結；routing seed1各一次。研究共1mapping／4routes（含舊hashcontrol），無新selector或seed／layout救結果。

完整任意輸入64×64原source／展開／時序重建operators最大誤差2.498e-16，64個完整六輸出POVM effects最大誤差1.249e-16；全部macro依賴與data／ancilla lifetime／protected idle重播通過。14states各準備10步，44個magic Move；6data×138＝828patch-steps，714idle，完整allocated聯集3408tile-steps。這是助教指定抽象模型與ideal logical語義，尚非encoded T／CCX注入、distance或decoded-error資格。

44實際orders／252pathcalls（含168modelprobes）保存完整pool；24front共有32個pool內去重ordered tuples，6multituple fronts中只有2處真正不同gate subsets／geometry（time61／127），其餘4處只是排列。沒有刪除較佳候選或把candidate當新application。Source-only primitive bound36不是可改善102步的證明；原12/11事後event-DAG工具重用後，actual source spans62、magiclinks66、observed-demand138、完整lease138，所有actor starts精確、無unexplainedgaps。兩個相同CCX分解在當時供應／資源政策下分別66／68步，不能以固定gate數推測完整成本或以local短path宣稱收益。

483完整tests一次通過（305.51s，9新contracts）；只讀source／clock／32候選重播和事後完整DAGreader通過。舊310snapshot逐byte不變。舊literal TA2/7保留，exactCCX extension1/7，完整TA聯集3/7；physical3/10及終端Pauli1/10分開，T支援不升格。0physical compile／MC／decode／DEM，**0 new shots、μ0**；noise／decoder／counts／CI／physical ideal／noisy／DEM hashes null；clock domains分欄，無τ／QEC／Stim轉換。

下一步先凍結此完整source／資源的必要原方法同CPU比較及完整時間評估，不重啟已失敗局部proxy／weights／seeds。全部已見來源只作development，held-out sealed，完整physical T／magic／correction仍為必要門檻。新code/raw集中一目錄、重用三導航頁；同學分支、已交簡報、舊frozen結果與次要線停止判定均保留。

[完整原碼差異、精確文獻／版本、raw／hash與重播](../../results/ta_ccx_2026-12-13/README_ZH.md)
