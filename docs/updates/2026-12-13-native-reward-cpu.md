# 2026-12-13 後續：原生 reward 與 CPU 接受上限

完成原生DASCOT兩個既有reward的完整Simon比較，新增可測的CPU接受契約。原source24→56事件／6wires／6outputs、CCX標準分解、mapping／9×9／16cold準備sites與TA profile全不改，直接傳原`criticality`／`gates_routed`；沒有新selector、L-turn、seed或layout調參。

| 同一完整source，每compile相同1CPU秒接受上限；各3次warm串行計時 | TA steps | compile wall median s | compile CPU median s |
|---|---:|---:|---:|
| 原criticality | 138 | 0.028972040 | 0.028711976 |
| 原gates_routed | 142 | 0.028188553 | 0.025385946 |

一個source配對gate-count0勝／0平／1負，不把重複計時當3獨立workloads。兩者皆未觸CPU上限，實耗不相同，不宣稱equal-consumed-CPU或compile加速。Budget使用ITIMER_PROF與process_time checkpoints，finalCPU>1即拒絕完整結果；C內signal可能延後，未承諾中止程序零overshoot。範圍含frontend source讀取／macro lowering／clock／原生搜尋／poolhash／ledger，setup／結果disk寫入／controls／獨立qualification另外列帳。

每mode44orders／252pathcalls（168modelprobes），22共同state／rawtrial pools一致；time127原R1選q0 T（R1=2、path9），gate-count三候選皆1而按原tie規則先q3（R1=1、path3）。後者q3早2步，但critical q0晚啟動2步、path變11而多運送2步，T結束136→140、最後CX結束138→142。這是完整policy比較，非只改一個決策的counterfactual。兩者CNOT bends42、T bends32相同，沒有L-turn總成本排序訊號；不任加每彎時間。

完整data patchsteps828→852、idle714→736、allocated聯集3408→3534、Magic Move44→46。兩份事後observed-demand DAG分別精確138／142、所有actor starts無gap；不是全域最優界或decision前score。六份完整schedule的64×64任意輸入operator、64個全六輸出POVM effects與原macro／資源／lifetime均通過；criticality三份原始timeline bytes精確重現舊無CPU cap reference。

493完整tests一次通過（286.94s，含10新contracts），最新只讀reader每pass驗證192份保存candidate，沒有新path/search。研究總10routes＝首次停止control2＋有效controls2／TAcompile6，0新mapping／physical compile／MC／decode／DEM，**0 new shots、μ0**。舊345snapshot逐byte不變，source覆蓋不變，physicalT及decoded any-error未升格，所有clock domains分欄／未驗證轉換null。

首次control核對因tuple／JSON list型別誤判而停止，完整raw／程式保存在stopped_v1，serialized paths／hash／RNG／counts其實全一致；只修型別比較、相同設計fresh worktree後完成比較。其後reader再因factory整數鍵轉字串排序錯誤而失敗，改用reader_v2直接核對原raw bytes；六份比較結果沒有重跑，compiler／protocol未改。原凍結reader、failure與provenance皆保留，README只指最新正確入口。

原Author＋Two弱訊號與One48／Two48控制全部保留，本輪不混稱它們或宣稱全原方法比較完成；舊ID-only lookahead cache的SCMR釋放假設需要resource-state adapter才能套TA。下一步補必要原方法完整資源／CPU預算對照或physical T協議，不用此結果重啟局部proxy／seed／weights。所有資料僅development、held-out sealed；同學分支、舊簡報與次要線停止判定不動。

[完整原碼差異、精確版本／文獻、raw與重播](../../results/native_reward_cpu_2026-12-13/README_ZH.md)
