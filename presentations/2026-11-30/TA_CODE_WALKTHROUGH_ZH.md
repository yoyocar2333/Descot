# 助教回饋與現場程式導覽

本文件配合2026-11-30新版簡報v5。主線是改善原DASCOT的完整SCMR路由步數，並量測搜尋時間。保留既有成果、完整對照及正式references。

## 開場的研究動機

> 我們閱讀原論文第4.3節後，注意到作者以這一步成功路由的criticality總和評估候選。Criticality已考慮下游依賴，但評分沒有實際試排下一個ready front。因此，當目前分數相同時，下一步可路由的工作可能不同。我們嘗試多試排一步，看看能否減少完整路由步數，並量測額外編譯成本。

這是本組從原方法與程式提出的改善假說，不是原作者自稱的缺陷，也不是說DASCOT沒有考慮未來。原論文[§4.3、Alg.2–3、p.82:13–15](https://arxiv.org/pdf/2311.18042v3)給出criticality成本及逐步搜尋；[原生criticality_fast](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L168)直接加總當前step的criticality。

最簡單的方法說明：**原分數加上下一步試排分數，只執行選中的這一步，再重新計算。** 多看一步的概念已有先例，Hamada等人的3D方法列於簡報[2]；我們是在此固定DASCOT實作上做增量比較。

## 原始GitHub與本組修改對照

原作者wisq固定於`97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`。本組沒有改寫該checkout的來源檔；執行期間的callback wrapper會於結束或例外時復原。以下連結為本次檢查的固定來源，行號可直接現場定位。

| 部分 | 原作者內容與位置 | 本組實際新增／沿用 |
|---|---|---|
| 架構與mapping | `architecture.py`、`phased_graph.py` | 沿用原架構與已凍結mapping；現場短示範不重跑mapping |
| 路徑與空間衝突 | [`sarouting.py:21 route_gate`](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L21)、[`97 try_order`](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L97) | 直接呼叫；保留移除已佔用頂點後的Dijkstra路徑，不新增L-path限制 |
| Criticality | [`sarouting.py:185 build_crit_dict_fast`](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L185)、`168 criticality_fast` | 沿用criticality定義與計算；R1是當前成功路由criticality總和 |
| 原生列舉／SA | [`sarouting.py:209 best_realizable_set_found`](https://github.com/qqq-wisc/wisq/blob/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca/src/wisq/sarouting.py#L209)、`385 sim_anneal_route` | Author＋Two保留driver及參數，換成R2 reward callback；R2可能改變自適應SA後續提案 |
| 原生Two評分 | 作者沒有此callback | [`author_two_step.py:39 FrontReward.score`](https://github.com/yoyocar2333/Descot/blob/35142efc13353da524508f5fc41dadcd2d68458a/author_two_step.py#L39)：移除實際執行IDs、建立下一front、試排、加總及cache；`:65`安裝／復原wrapper |
| 有界順序搜尋 | 沿用作者criticality與路徑原語 | [`lookahead.py:51 candidate_orders`](https://github.com/yoyocar2333/Descot/blob/35142efc13353da524508f5fc41dadcd2d68458a/lookahead.py#L51)、`:130 Engine.choose`、`:179 schedule`：本組候選串流、預算與R1/R2選擇 |
| 可追溯比較 | 本組測量支援 | `saturation.py:routing_hooks`提供雙方共用的state-seeded RNG與計數；`run_original_objective.py`保留完整來源trace；`validation.py`獨立檢查完整合法路由 |

**Author與One48接近之處是R1評分，搜尋實作不同。** Author＋Two回答「在原方法直接加Two」；One48／Two48回答「有界順序搜尋與前瞻的效果」。原生對照是同參數；One48／Two48是同48個evaluation units，兩者都不能直接叫同CPU。

## 三分鐘現場導覽

1. 開原作者`criticality_fast`：指出只對本step成功執行的gate加分。再開`build_crit_dict_fast`：說明下游依賴原本就有納入。
2. 開`author_two_step.py`的`FrontReward.score`：只看`now`、`next_remaining`、`rolled`、`future`與`return now+future`。這就是直接在Author上加Two的改動。
3. 開`lookahead.py`的`candidate_orders`與`Engine.choose`：說明One48／Two48額外改了候選搜尋，不把它混稱成只有reward改變。
4. 執行下面短示範，先看公開來源26／26／25／25步，再看相同16候選的16／15步。輸出是完整路由，不是只示範單一步。

## 實際可執行環境

在repository根目錄執行，使用Python3.12。第一次需可連GitHub與套件來源，下載鎖定的wisq與依賴；`setup.sh`也會執行測試。

```bash
bash setup.sh
.venv/bin/python run_ta_walkthrough.py --output results/ta_live_01
```

若環境已備妥，只需第二行。每次換一個新的output名稱，避免覆蓋記錄。示範固定兩個已看過的案例、mapping與seeds，沒有調參選項；六份完整排程必須與封存hash一致才成功。終端輸出、`summary.json`與各方法的完整JSON可一起給助教看。

2026-11-28本機實跑：Python3.12.14，requirements-lock中所有`==`精確版號檢查通過，上游來源無tracked修改，六份排程全合法且符合封存hash。詳細記錄在`results/ta_walkthrough_2026-11-28/`。本地已備環境驗證成功；報告前應在實際展示電腦先完成安裝及同一條示範命令。

| 示範 | Author | Author＋Two | One48 | Two48 |
|---|---:|---:|---:|---:|
| 完整公開3_17_13、Compact、seed1 | 26 | 26 | 25 | 25 |

| 固定16候選機制案例 | One-pool16 | Two-pool16 |
|---|---:|---:|
| 第二次決策的當前R1 | 74 | 74 |
| 同一候選池重評的下一front | 61 | 62 |
| R2 | 135 | 136 |
| 完整路由步數 | 16 | 15 |

兩組資料用途不同：公開改善由順序搜尋找到；固定池合成案例說明前瞻如何區分目前同分的選擇。檔名中的`held_random`是歷史名稱，這些已看過資料在本次全部屬development，沒有新held-out宣稱。

## 自己分析好處與代價

| 改動 | 好處與證據 | 代價與實測 |
|---|---|---|
| 試排下一front | 使用原路徑原語檢查幾何可行性，同16候選案例把目前74／74的平手分成下一步61／62，完整16→15步 | 增加route calls；有限視野不保證全局較好，完整保留18→19步的退步例 |
| 有界順序搜尋＋Two48 | 既有24個合成配對，對Author中位深度−2.42%、對One48−3.69%；公開來源順序搜尋亦有6勝4平 | 公開3_17 Compact的Two48時間比1.327，One48已達相同步數且時間比0.946，應依收益選較簡單方法 |
| 原生Author＋Two | 直接測試助教關心的「原方法上修改」，合成最好例62→55步 | 合成中位深度−0.55%、時間1.115；公開60對同深度、時間1.063，保留作development control |

講法採成果優先：**我們完成兩個可區分的增量，展示有效案例並量化成本。** 方法選擇依這些測量，並保留全體比較。單次現場計時只是smoke run，不取代簡報中獨立串行三次的凍結計時。

本輪6次固定示範路由，另有測試內部呼叫；**0 new shots、0 physical compilations**。沒有新增Monte Carlo、DEM校準、資料挑選或研究結論。
