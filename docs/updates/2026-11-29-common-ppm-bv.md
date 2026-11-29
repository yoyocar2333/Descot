# 完整BV共同PPM契約：兩個順序保留為不同實體電路

2026-11-29，Asia/Taipei。從遠端研究分支`e8e24b7d5da6afe1a4e0268ed07580839d6f9bac`重新clone，核對最新AGENTS、報告後計畫、歷史ROADMAP／benchmark計畫、11/28原生BV控制及實際raw records後執行。依本次明確讀出研究續行要求推進一個方法支援增量；沒有修改任何簡報、組員版本或凍結結果。

## 新增了什麼，為何有用

先前九個gate-level BV plans經native frontend全部化成同一電路，無法在該表示中比較排程。本次新增[共同PPM契約](../COMMON_PPM_CONTRACT_2026-11-29_ZH.md)，固定**同一完整公開來源、兩個原始輸出、placement、birth orientation和三patch全程存活期**，保留兩個commuting-PPM的全部順序。

兩個順序都實際進入原作者CircLS物理builder，得到不同的完整ideal／noisy circuits及DEMs；source、原始classical mapping及旗標都保留。這補上同Pauli表示／存活期的實體比較介面，沒有將已知Pauli傳播、PPM換序或作者lifetime hook稱為新演算法。

## 本次實測證據

| 項目 | 結果 |
|---|---:|
| 主批原生physical compilations | **16**，開始／完成journal均16 |
| 真正候選 | 全部2個PPM順序，各8種signed inputs |
| 完整來源 | 9原指令、13個lowered source IDs |
| 原始輸出／保留data patches | 2／3，含未量測旗標 |
| 完整來源X/Z generator比對 | 96項 |
| 真實physical Pauli讀出fault probes | 32項，全通過 |
| 完整理想作用／符號、DEM determinism與distance3 | 全16份通過 |
| 主條件不同ideal／noisy／DEM hashes | 各2份 |
| 完整common-device ideal／noisy DEM replay | 4份逐一精確相同 |
| 新研究shots | **0**；counts／CI=null |

兩候選都使用同159-site coordinate catalogue、65 Stim TICK、10個native measurement-containing moments、815 qubit·measurement-moments。三patch的完整實體live windows皆1..10；所有data／ancilla／corridor holding intervals及QUBIT_COORDS均保存。完整logical PPM ledger皆6 patch·PPM-layers lifetime、2 patch·PPM-layers protected idle，q1／q2早等待與晚等待的位置互換。

上述單位分開保存：CX routing step／H layer／template block-z／QEC rounds填null，沒有把原作者欄名`qubit_rounds`或`T1_rounds`直接叫QEC rounds。邏輯層idle帳也不冒充實體idle-moment歸因。

原作者`prepare(...,scheduled=True)`在共同IR選ppm01，該無cap reference保留在完整池。兩個offline資源控制各讀相同2 rows、相同2-row budget，全部平手，保留reference。這不是online同CPU原方法勝負，也沒有以不同hash宣稱完整解碼率不同。

## 時間與預算帳

16次物理編譯共32個native `_route_result` requests。每筆分開存frontend、native route-result時間、compile其他時間、graphlike detector pass、exact validation、noise／DEM／decoder construction及distance。`compile_inclusive = route_result + compile_other`，不重複相加；route hook只是原生函式邊界，沒有冒充完整router／scheduler時間。

另有一次原native scheduled frontend查詢以定位reference，沒有physical compile；其時間未獨立instrument，明列null，不計為零成本。兩個resource scorer各2-row visits的耗時獨立記錄，沒有校準或Monte Carlo／sampling decode。主批物理編譯在完整pytest開始前結束，逐call秒數只作工作量帳，不作效能優勢推論。

原11/28的native optimized／first-use控制與所有舊gate-level候選保留；不拿其73TICK和本次full-lifetime／row-major的65TICK作跨政策收益。沒有加人造cap，159-site union是比較catalogue，不是實測硬體容量；實際硬體導出的限制仍待建立。

## 文獻與採納判定

本次先重新取得原始頁面及固定artifact。Hamada v6、O3LS v1、SPARO v2、Synchronization v1、AlphaSyndrome v2的原始頁面及submission history可取得；CircLS v2、Demand-Driven v1、Patchwork v1的HTML/PDF回傳DisabledError，沿用先前已讀固定版並明列本次未完成全文／最新版查核。CircLS artifact固定`1501f632f28e54188e57042abeaf450c3a300870`，其文件化PPM/lifetime hooks與相關原碼已直接閱讀及執行。

方法重疊、未確認O3LS／SPARO artifact、observable／decoder-aware先例與存取結果完整列於`results/common_ppm_bv_2026-11-29/literature_versions.json`。PPM換序及lifetime政策已有原作者接口；本次只採納為共同方法支援與完整公開應用整合，沒有新穎性或decoded收益主張。

## 驗證與研究決策

Python3.12.14／主鎖及固定TQEC revision保留，另以既有hash lock建立隔離nwqec0.1.2／pandas3.1.1 overlay，兩環境pip check通過。7個針對性測試通過；完整suite為**277 passed in417.10s**。獨立完整artifact replay已重算16份noise／DEM／physical occupancy、32個fault probes及4份common-device DEM，沒有重編譯或取樣；原始log與快照hash見本次結果目錄的testing／snapshot記錄。既有suite內的p=0測試呼叫另計，不混入研究shots或16次主批編譯。

**本次完成共同Pauli-IR／固定placement／完整lifetime的一項實體支援，沒有通過整個方法比較或取樣門檻。** 下一步先接通完整physical idle-moment歸因與online候選預算，並繼續必要原法的共同支援與硬體資源契約；之後才決定有機制支持的讀出成本修訂、development pilot／校準與完整取樣前凍結。

Raw equal-Pauli v1維持停止，沒有新成本、沒有模型調參；held-out來源家族／labels仍sealed，sampling permission=false，通用scheduler **μ=0**。沒有新Monte Carlo資料，**0 new shots**，不將本次兩個不同hash當完整any-error改善。
