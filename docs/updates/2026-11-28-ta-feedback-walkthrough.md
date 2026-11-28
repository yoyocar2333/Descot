# 新版簡報的助教回饋：原論文限制、簡單改法與可跑程式

日期：2026-11-28（Asia/Taipei）。使用者補充截圖是助教對**新版簡報**的意見。本次只處理新版簡報與現場程式導覽，保留舊簡報、組員版本及所有凍結科學結果。

## 新增內容與用途

- 新版v5共22頁，約14分22秒。第4頁先說明原論文的評分與本組觀察到的限制，再呈現完整公開電路的改善；第8頁用「多試排一步，只執行目前這一步」解釋R2；第9頁新增原始程式／本組修改對照；第18頁一起分析好處、額外route calls與有限視野。
- 保留Two48的合成深度收益、完整公開來源6勝4平、直接Author＋Two消融、全部公開比較列、獨立計時、反例及正式references。科學數據仍指向固定研究快照`35142efc13353da524508f5fc41dadcd2d68458a`，未因簡報修訂改變結論。
- [現場導覽](../../presentations/2026-11-30/TA_CODE_WALKTHROUGH_ZH.md)列出精確原始函式、固定revision、哪些沿用／新增、三分鐘開啟順序及Python3.12啟動命令。
- 新增`run_ta_walkthrough.py`：固定來源、mapping、seed及六個示範方法，直接重跑完整排程並檢查來源／合法性／既有schedule hash。原生wisq來源無修改，callback wrapper結束會復原。

## 原論文對照

重新讀取Molavi等人[arXiv2311.18042v3](https://arxiv.org/pdf/2311.18042v3)，第4.3節與Alg.2–3（p.82:13–15），以及固定wisq的`criticality_fast`、`build_crit_dict_fast`、`best_realizable_set_found`與`try_order`。

原方法已透過criticality考慮下游依賴，其成本對當前路由step加總criticality。本組推論的改善機會是：目前同分的選擇，實際下一front可路由的工作可能不同，因此新增下一front試排。這是本組分析與待檢驗的改動，不宣稱作者完全忽略未來，也不把lookahead概念稱為首創。正式原論文、Hamada先例、來源與本組結果引用均保留。

## 本次實測

Python3.12.14，lock中所有`==`精確依賴版號符合，原生wisq固定`97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`且來源無tracked修改。

| 完整示範案例 | 方法 | 步數 | 驗證 |
|---|---|---:|---|
| 公開3_17_13 Compact seed1，36來源操作、31路由閘 | Author | 26 | 合法、完整trace、凍結hash一致 |
| 同上 | Author＋Two | 26 | 合法、完整trace、凍結hash一致 |
| 同上 | One48 | 25 | 合法、完整trace、凍結hash一致 |
| 同上 | Two48 | 25 | 合法、完整trace、凍結hash一致 |
| 既有random24_s41 SquareSparse seed3，同16候選 | One-pool16 | 16 | 完整路由合法、凍結hash一致 |
| 同上 | Two-pool16 | 15 | 完整路由合法、凍結hash一致 |

機制案例第二次決策實際重現R1為74／74、下一front為61／62、R2為135／136。上述六次為固定development重現示範，不增加效能樣本或新held-out宣稱。單次smoke timing不取代簡報中的獨立串行三次計時。

完整既有測試：**270 passed in367.20s**。本次CLI本身也檢查六份完整排程、目前同狀態／同候選池，以及固定預期分數；沒有改動科學scheduler。**0 new shots、0 physical compilations**。另有測試內部路由呼叫，不混入六次示範或論文效能樣本數。

## 可追溯快照與簡報檢查

- `results/ta_walkthrough_2026-11-28/`保存取樣前寫出的執行protocol、code/source/input hashes、journal、summary、驗證與測試記錄。
- `archives/ta_walkthrough_2026-11-28.zip`保存9個完整raw/protocol檔，43,954bytes，SHA256 `d4261edbf910c40fd9d1420dd71abca5770e3432b5e79054e019f576114b96e7`。逐檔讀回與原bytes相符；所有凍結程式hash仍相符。
- 新版原生簡報已儲存於相同新版deck，sequence15。四張修改／新增頁各自全尺寸檢視，整份22頁總覽檢查；所有頁碼與講者備註完整，既有測量表與chart數值保留。視覺與結構記錄見`visual_qa_v5.json`。
- [繁中講稿](../../presentations/2026-11-30/SCRIPT_V5_ZH.md)、[問答](../../presentations/2026-11-30/QA_V5_ZH.md)、[正式引用](../../presentations/2026-11-30/REFERENCES_V5_ZH.md)同步更新。

## 下一步

在週一實際展示電腦先安裝Python3.12鎖定環境，執行`run_ta_walkthrough.py`並保留輸出，依三分鐘函式導覽排練。本機已備環境通過，不宣稱另一台電腦的全新安裝或Windows已驗證。沒有新增實驗需求：本次助教回饋由動機、歸因、取捨與可跑展示直接回應。後續研究仍依原目標計畫，先擴充完整公開來源與固定CPU比較。
