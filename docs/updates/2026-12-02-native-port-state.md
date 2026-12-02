# 12/02原生方向state已接進選路，實際XY原樣進backend

本輪完成下一個必要實作：在pinned原生wisq上以**15 additions／2 deletions，淨增13行**接入optional front-state與方向端點。Driver／enumeration-SA／criticality／Dijkstra沿用；不改reward、不加L-turn懲罰。H-first完整source prefix提供方向、位置與Pauli frame，四個CX實際選中的所有XY頂點原樣lift到既有兩slice／odd-kink backend，不用canonical替代路徑。

Default hs4及含T的3_17_13 Compact兩個完整records，除timings外，全部paths／observer／搜尋與score counters／最終Python+NumPy RNG hash皆對上既有凍結參考；其餘原生函式AST一致。沒有重做84組批次，沒有換seed或救Author+Two弱訊號。

完整公開hs4仍保留32操作、4原輸出。2個front的實際方向分別為[1,0,1,0]／[0,1,0,1]；CNOT端點隨state沿X／Y軸選取。5份完整ideal physical circuits（原始Z讀出＋4conjugate-X資格驗證）均通過原source／frame／完整basis／16種signed-input／4個末端physical probe驗證；每份3672detector flows。X variants是相位資格驗證，不當新benchmark家族或替代完整原輸出。

主電路為2SCMR slots、7H layers、27block-z、636Stim TICK／637moments，4data完整存活2548patch·moments、logical protected idle560patch·moments，20logical-H牆型交換。相對既有canonical lowering，makespan持平；actual sites620→618僅列不同時空實作觀察，不稱同CPU／同pool演算法收益。舊canonical、更好並行候選與無cap基準均保留，第一個turn lift也不聲稱最佳pivot。

**Nominal d3，新的measured fault distance=null**；identity patch rotation／movement及τ／QEC／固定ns轉換仍null。不以ideal／phase checks冒充距離驗證，不開新DEM成本／noisy pilot。所有資料為已看過development；完整public／含T／feedback支援及原方法／held-out門檻保留。

中斷前完整suite297 passed（289.98秒）＋封存後artifact1 passed（0.96秒），合計298項覆蓋，獨立replay通過。提交前環境中斷，後續找回**原117份runtime、167份raw及原ZIP hash**，不是重建研究資料。Venv與依賴仍在，只需補回遺失的Python3.12.14直譯器，再核對所有lock版本。部分暫存logs缺失，恢復後重跑軟體suite／compile-free replay；實際新測試logs與elapsed見[驗證彙整](../../results/native_port_state_2026-12-02/verification.json)。中斷歷史保留於[交接紀錄](2026-12-02-native-port-state-checkpoint-blocked.md)。

原批次**3routes（2default controls＋1oriented）、5ideal physical compiles、0 new shots、0新noisy compiles，μ=0**；恢復後0新research routes／physical compiles。原raw ZIP SHA256仍為`79b9e81be8193b9afdf5808f51ec1c037f95d833742d0a26b89fb6a04227c826`。Routing／state callback／scorer／lowering／compile／ideal verification分帳，不作速度比較。Noisy／DEM hashes、counts／CI=null。Stim signed flow API每call有2^-256文件界；Pauli差分為已知Clifford代數，不稱首創。

**恢復後完整suite298 passed（265.55秒），五份compile-free replay再次通過**；117份main runtime bytes精確對上已提交source／raw checkpoint `1e60df8b42f7e73a434135a3ed603e10a267bd3f`。新logs及verification隨本次提交，不重造遺失的舊暫存logs；原研究batch未重跑。

[完整原碼、方法重疊與圖](../NATIVE_PORT_STATE_2026-12-02_ZH.md) · [結果／raw／測試／重播](../../results/native_port_state_2026-12-02/README_ZH.md)。本例沒有時間改善訊號，不在此調權重；保留為回歸，下一步補protocol／distance資格與可支持操作時間，再找完整backend支持且有真實不同makespan候選的公開來源。已交簡報與secondary DEM/readout線保持原樣。
