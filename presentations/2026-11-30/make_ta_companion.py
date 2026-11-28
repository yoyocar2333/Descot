"""Build v5 talk material and its versioned reference map. No experiments."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
d = json.loads((HERE/'presentation_v5.json').read_text())
b = json.loads((HERE/'references_v4.json').read_text())
assert len(d['slides']) == 22
order = d['order_from_v4']
pages = {old: i+1 for i, old in enumerate(order)}
b['citation_map'] = {str(pages[int(n)]): ids for n, ids in b['citation_map'].items()}
b['citation_map']['9'] = [4, 6]
b['citation_map'] = dict(sorted(b['citation_map'].items(), key=lambda x: int(x[0])))
b['presentation_version'] = 'v5: paper motivation first, code ownership and executable demonstration'
b['new_routing_executions'] = 6
b['routing_execution_role'] = 'Fixed development reproduction demo, not a new performance experiment'
(HERE/'references_v5.json').write_text(json.dumps(b, ensure_ascii=False, indent=2)+'\n')
by_id = {r['id']: r for r in b['references']}
script = ['# 11/30 繁中逐頁講稿 v5', '',
          '先交代原論文的具體評分限制，再簡單解釋多試排一步。保留成果優先、完整比較與正式references。', '']
for i, slide in enumerate(d['slides']):
    ids = b['citation_map'].get(str(i+1), [1, 2, 3] if i==20 else [4, 5, 6] if i==21 else [])
    slide['source_text'] = 'Slide reference map:\n'+'\n'.join(
        f'[{r}] {by_id[r]["title"]}. {by_id[r]["url"]}' for r in ids)
    if i==3:
        slide['source_text'] += '\nOriginal score: §4.3, Alg.2–3, p.82:13–15. The limitation is our analysis of the original reward and pinned code.'
    if i==8:
        slide['source_text'] += '\nLive demo and function map: presentations/2026-11-30/TA_CODE_WALKTHROUGH_ZH.md; run_ta_walkthrough.py, research/2026-11-16-problem-driven. Demo role only, not additional performance evidence.'
    script += [f'## {i+1:02}｜{slide["title"]}（約{slide["seconds"]}秒）', '', slide['script'], '']
seconds = sum(s['seconds'] for s in d['slides'])
script += [f'共22頁，預估{seconds//60}分{seconds%60}秒。', '',
           '程式導覽與啟動命令見TA_CODE_WALKTHROUGH_ZH.md。正式引用與精確版本見REFERENCES_ZH.md。', '',
           '6次固定案例完整路由重現，另計測試內部呼叫。0 new shots、0 physical compilations。']
(HERE/'SCRIPT_V5_ZH.md').write_text('\n'.join(script)+'\n')
(HERE/'presentation_v5.json').write_text(json.dumps(d, ensure_ascii=False, indent=2)+'\n')
md = (HERE/'REFERENCES_V4_ZH.md').read_text().replace('v4每頁引用對照', 'v5每頁引用對照')
md = md.replace('第20頁為正式論文，第21頁為固定版本程式／資料。正文14頁',
                '第21頁為正式論文，第22頁為固定版本程式／資料。正文15頁')
md = md.replace('第5頁圖', '第6頁圖')
md = md.replace('本輪只更新引用，**0 new shots、0新路由執行、0 physical compilations**。原264測試與研究數字保留，沒有重新取樣或改動凍結結果。',
                '本輪新增6次固定案例完整路由重現，**0 new shots、0 physical compilations**。270測試通過，科學數字與凍結結果保留。示範不新增效能結論。')
start = md.index('| 簡報頁 |')
end = md.index('\n## 教師追問時的界線', start)
table = ['| 簡報頁 | 引用編號 |', '|---|---|']
table += ['| '+n+' | '+', '.join(f'[{i}]' for i in ids)+' |' for n, ids in b['citation_map'].items()]
(HERE/'REFERENCES_V5_ZH.md').write_text(md[:start]+'\n'.join(table)+'\n'+md[end:])
qa = (HERE/'QA_V4_ZH.md').read_text()
for before, after in [('# 11/30 問答 v4：先講成果，再解釋方法', ''),
                      ('第5頁', '第6頁'), ('第13至16頁', '第14至17頁'),
                      ('第11頁', '第12頁'), ('第17頁取捨', '第18頁取捨'),
                      ('第20、21頁', '第21、22頁'),
                      ('Python3.12.14與固定依賴的研究增量曾通過264項測試；本輪為簡報敘事調整，未重跑研究實驗。',
                       'Python3.12.14與固定依賴的既有270項測試本輪全數通過，另直接重現六份完整示範排程。本輪未新增效能實驗或Monte Carlo取樣。')]:
    qa = qa.replace(before, after)
qa = '# 11/30 問答 v5：先回答助教的問題\n\n'+'''## 原論文哪裡值得改善？

原方法用當前成功路由的criticality總和挑選下一步。Criticality已包含下游依賴，但沒有試排下一front。同分的當前選擇可能讓下一步不同，這是我們用R2檢驗的改善機會。原文§4.3、Alg.2–3與criticality_fast支持原分數的描述，限制與改動是本組分析。

## 多看一步到底做了什麼？

先試排目前一步，再試排執行後的下一front，把兩步分數相加。只執行選中的第一步，接著重算。固定同16候選案例，當前74／74，下一步61／62，完整路由16→15步。

## 你們改了什麼？哪些沿用？

mapping、架構、criticality與路徑原語沿用。Author＋Two保留原生列舉／SA，在author_two_step.py新增reward callback。One48／Two48在lookahead.py新增有界候選串流與預算。本組另外做完整來源trace、合法性驗證及公平測量支援。精確函式與行號見TA_CODE_WALKTHROUGH_ZH.md。

## 有什麼好處和代價？

好處是用實際下一front可行性區分現在同分的選擇，Two48在既有合成配對對Author中位深度改善2.42%。代價是多試排的CPU與有限視野。公開來源One48已找到相同步數，較簡單也較快；選方法要一起看深度和成本。

## 現場能直接跑嗎？

已在Python3.12.14鎖定環境實跑run_ta_walkthrough.py，六份完整排程全合法、與凍結hash符合。用新的output目錄可重跑。需要先在展示電腦備妥環境，套件不隨講稿包提供。單次現場時間不取代簡報的獨立三次計時。

## 既有結果的其他問答

''' + qa
(HERE/'QA_V5_ZH.md').write_text(qa)
(HERE/'README_V5_ZH.md').write_text(f'''# 11/30 簡報 v5：依助教回饋連起動機與實作

22頁，約{seconds//60}分{seconds%60}秒。第4頁先解釋原論文的具體評分限制，第8頁一句話說明多看一步，第9頁對照原作者與本組程式，第18頁一起分析好處、代價及完整反例。完整測量表、成果與references保留，第21–22頁為正式引用。

排練用SCRIPT_ZH.md與QA_ZH.md。現場程式開啟順序、精確函式及兩行啟動命令見TA_CODE_WALKTHROUGH_ZH.md。ROUTING_DEMO.html是既有結果的瀏覽展示；run_ta_walkthrough.py是實際重新執行路由的短示範，兩者用途不同。

成果仍由凍結科學快照35142ef支持：24合成配對Two48對Author中位深度−2.42%、對One48−3.69%；完整公開3_17_13 Compact為6勝4平，One48時間比0.946。原生Author＋Two及完整公開對照全部保留。

本輪新增6次固定案例路由示範，全部合法並符合既有schedule hashes；這是重現證據，不新增效能結論。0 new shots、0 physical compilations。新計時只供現場smoke run，不替換簡報中的獨立串行三次計時。舊簡報、同學版本、v1–v4及凍結結果保留。
''')
print(json.dumps(dict(slides=len(d['slides']), seconds=seconds, citations=len(b['citation_map'])), ensure_ascii=False))
