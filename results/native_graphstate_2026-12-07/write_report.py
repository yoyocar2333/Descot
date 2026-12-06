"""Write Traditional-Chinese reports only after complete research/replay passes."""
from pathlib import Path
import json,re
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent


def read(name):return json.loads((OUT/name).read_text())


def write():
    s=read('summary.json');a=read('analysis.json');v=read('verification_exact.json');archive=read('archive_info.json')
    assert s['status']==v['status']=='pass' or (s['status']=='complete' and v['status']=='pass')
    assert read('cold_suite_execution.json')['exit_code']==0
    p=json.loads((OUT/'artifacts/program.json').read_text());proto=read('protocol.json');counts=s['execution_counts'];rows=a['candidates']
    scope=read('adapter_scope.json')
    scope['legacy_parse_front_fields']={k:p[k] for k in ['dag_fronts','strict_instruction_depth','max_ready_cx','incomparable_cx_pairs']}
    scope['active_DAG_contract']='Parse-time summary fronts above precede original-CZ macro-edge augmentation. Active implementation DAG is program.operations[].predecessors;original DAG is program.original_operations[].predecessors. All actual plans/timelines/original-event ledgers use these active edges.'
    (OUT/'adapter_scope.json').write_text(json.dumps(scope,indent=2,sort_keys=True)+'\n')
    times='\n'.join(f"| {r['mode']} | {r['metrics']['scmr_routing_time_steps']} | {r['metrics']['h_layers']} | {r['metrics']['template_blocks_z']} | {r['metrics']['stim_ticks']} | {r['metrics']['emitted_moments']} |" for r in rows)
    resources='\n'.join(f"| {r['mode']} | {r['native_total_ancilla_faces']} | {r['native_total_full_contact_bends']} | {r['metrics']['physical_sites']} | {r['metrics']['data_patch_moments']} | {r['metrics']['protected_idle_patch_moments']} | {r['full_gate_ancilla_reservation_moments'] if 'full_gate_ancilla_reservation_moments' in r else r['full_gate_ancilla_face_reservation_moments']} |" for r in rows)
    lower='、'.join(str(r['declared_profile_critical_path_lower_bound']['emitted_moments']) for r in rows)
    stages=read('timing.json');totals={}
    for t in stages:totals[t['stage']]=totals.get(t['stage'],0)+t['seconds']
    timing='\n'.join(f'| {k} | {value:.6f} |' for k,value in totals.items())
    rawhash=read('artifact_hashes.json');nraw=len(rawhash)
    doc=f'''# 完整公開 graph-state：原生候選、CZ／隨機讀出支援與資源取捨

日期：2026-12-07（Asia/Taipei）。依11/30報告後主線，本輪把一份完整 MQT Bench graph-state 接到原生 DASCOT 與完整編碼時間軸。**13 個原始操作全保留，三個事前固定控制得到兩份不同且已資格化的完整幾何**；不再增加 hs4 動作變體或 LPN singleton 調參。

採納完整 CZ／rank0 隨機輸出介面與可重播候選池。Native 降冪控制的總 ancilla 路徑面數 **60→44（−26.67%）**，較短的幾何保留為資源參考；兩個新控制相對 Author 的完整 quantum emitted makespan 都平手。本輪沒有時間收益或新演算法首創的主張。

## 完整來源與原碼改動

公開生成器：[MQT Bench graphstate.py](https://github.com/munich-quantum-toolkit/bench/blob/b57dd56fad0eb121f3acb94b57c682255b49fe5e/src/mqt/bench/benchmarks/graphstate.py)，revision `b57dd56fad0eb121f3acb94b57c682255b49fe5e`、Git blob `9af5b82ce79a99fe75b70c790830f52dc87fda34`。固定 `num_qubits=4,degree=2,seed=1`，在任何生成／routing／physical 結果前保存 [admission freeze](../results/native_graphstate_2026-12-07/admission_freeze.json)。這是公開 generator 的完整固定特化，不是從其他應用抽出的 kernel。只略去 registry import／decorator，函式本體 AST hash固定；MIT license與未修改generator都在 [source manifest](../benchmarks/public_2026-12-07/manifest.json)。NetworkX3.7／Qiskit2.5.2及其餘依賴固定。

| 表示層 | 實際內容 | 不能混稱的量 |
|---|---|---|
| 原始完整邏輯來源 | 4H＋4CZ＋1barrier＋4measurements，共13操作／4輸出 | 普通來源圖本身不是容錯QC |
| 明示 implementation DAG | 每CZ完整展開為 H(target),CX,H(target)，共12H＋4CX＋barrier＋4readouts＝21操作；不取消任何H | source CZ與實作CX IDs分開；保留每個macro predecessor edge |
| 原生 SCMR | 四個CX送入原driver／enumeration-SA／criticality／Dijkstra，三個slots，中間兩CX保持並行 | local H不占SCMR slot，不能宣稱零 physical 時間 |
| 編碼電路／事件圖 | 固定TQEC50fa221輸出理想Stim circuits，全部H牆型交換／中間ancilla／data lifetime／readout records保存 | LS τ／QEC rounds／ns均未驗證，保持null |

CZ恆等式用原始 CZ 矩陣與完整 expanded Stim tableau **獨立核對，包含global phase**。每個原始source ID連到全部implementation parts，原source的quantum／barrier／classical predecessors加在首個part前；每案 `original_events.json` 逐邊核對。四個原始量測與classical mapping完整保留。來源沒有T／feedback／magic-state，沒有為支援而刪除或替換它們；含T／Sdg／feedback來源的拒絕分母繼續保留。

wisq固定 `97c12a5e22cf16e37288c60a0a5735c58c6fe8ca`，隔離working copy套用原有observer／port-state兩個小patch；[實際diff](../results/native_graphstate_2026-12-07/native_worktree.diff)可review，本輪沒有新增wisq檔案改動。Default unit-time hs4 hash `77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92` 實際重現。Mapping是事前固定的對角位置 `(0,0),(3,3),(6,6),(9,9)`，沒有執行新的mapping optimizer；原native driver與path primitives沿用。

新 [native_graphstate.py](../native_graphstate.py) 提供完整來源展開、原source DAG／event ledger、rank0資格與native-order controls；[run_native_graphstate.py](../run_native_graphstate.py) 提供凍結／執行／重播。Author仍用原criticality選擇；升／降冪只是從作者**已實際試算過**的orders選出結構控制，不叫Author+Two／One48／Two48或新的time-aware scorer。原搜尋先完整執行，沒有新增path search或移除候選，hooks結束會恢復。

## 同一來源、資源與候選證據

三個控制共用完整source、mapping、11×11原生board、routing seed1及原native參數。中間ready2：唯一orders為 `[0,1]`／`[1,0]`，原程式含initial duplicate共試算3次；每完整route的front試算為1／3／1，共5 calls、8 gate-route calls。四個native CX的criticality為 `[3,2,2,1]`，三front的總reward為 `[3,4,1]`；中間兩個可全部路由的orders皆為2+2=4，因此可以出現幾何不同的平手。這是原native CX投影的dependency-depth查表，不是把source H或physical時間算入原R1。

| 控制 | SCMR slots | H layers | template block-z | Stim TICK | emitted moments |
|---|---:|---:|---:|---:|---:|
{times}

| 控制 | 四CX ancilla面數總和 | contact bends總和 | physical site聯集 | data patch·moments | protected idle | 全gate ancilla face·moments reservation |
|---|---:|---:|---:|---:|---:|---:|
{resources}

升冪與Author是exact duplicate，保留各自native raw／計時與alias，沒有當成第三個獨立physical幾何。降冪使中間 `CX(1,2)` 的ancilla面數21→5，`CX(0,3)`仍17；每個CX實際stage均63emitted moments。兩路的 `CX(0,3)` 長度同17、方向／端口相同，但contact bends4→8而stage仍63；全電路bend總和皆20。**此已資格化profile沒有每彎固定加時間的訊號，總L-turn成本亦無法區分這兩份幾何；不新增L-turn預設權重。**

![兩份完整原生幾何的中間並行front](../figures/native_graphstate_geometry_2026-12-07.svg)

所有data從0存活到700，完整等待分段保留。Ancilla硬合法性用每個gate完整中間XY footprint核對，原生路徑／兩臂graph／每層發射slices均在raw；上表face·moments是整個footprint保留整段CX stage的保守資源帳，與逐cube emitted-slice帳分開，沒有冒充最小實際硬體存活量。固定board是宣告的backend模型資源，不是真晶片cap；沒有加額外cap或刪原較好並行候選。全部basis／候選的共同physical-coordinate catalogue為 **{a['common_catalogue_size']} sites**，hash與完整座標隨 [analysis](../results/native_graphstate_2026-12-07/analysis.json) 保存；個別circuit的site聯集不等於晶片容量或peak硬體節省。

## 為什麼這份來源不再調縮時權重

完整21操作DAG、固定CZ三步分解及本backend emitted-duration下，H=70、CX=63、末端readout=21、barrier=0。保留的macro DAG有三個CZ的critical chain，因此一條critical path為 `70+3×(70+63+70)+21=700`。從實際事件獨立計算的三個lower bounds為 **{lower}**，全部達到。這個下界只限定當前非抵銷分解／macro依賴／發射時鐘，不是任意lattice-surgery協議或device-return wall time的全域最優證明。

![完整來源的實際編碼事件時間軸](../figures/native_graphstate_timeline_2026-12-07.svg)

因此本輪採納完整公開source及resource geometry參考，**停止在此4q來源調seed／time-score／L-turn**。下一步先要求新完整來源在固定backend時間模型下確實有時間slack／不同合法makespan，或補必要gate／protocol支援，再投入更多全basis編譯。這是有證據的研究篩選，不把模型下界平手當成整個研究問題的否定。

## Rank0不等於沒有四個輸出

原始graph-state全Z量測有四個intrinsic random bits：16種 `[c0,c1,c2,c3]` 字串各1/16。因此原應用deterministic observable rank=0，不能為了TQEC方便就替換成單一parity。v1在convenience correlation finder拒絕空rank時，於任何physical compile前停止；[原停止紀錄與146檔capsule](../results/native_graphstate_stopped_v1_2026-12-07/README_ZH.md)保留2次已完成routes、9次graph lowering、0compile／phase／scan／shots。修正明確採用作者已有 `compile_block_graph(observables=[])`：先逐項證明原source所有非平凡Z characters皆非確定，再核對backend underlying ZX finder也回空清單；沒有catch其他錯誤或刪physical量測。原source／layout／native bytes與所有舊graph-state函式AST不變，兩個route records按hash exact reuse，新做另兩個控制，沒有seed rescue。

每份完整幾何都事前固定九組boundary circuits：八組覆蓋全部8個source X/Z generators，只有 `original_z` 保持原準備／讀出。其他八組是完整channel資格，不算八個應用。八組各保留rank1 correlation basis；source unitary／phase／input-final位置probes及局部fault-set distance3皆通過。Rank0原應用沒有distance/error observable，該欄填null，不把rank1 generator距離冒充四輸出decoded-any-error。

原應用全部四個final-data parity rows及classical records保存。兩個不同完整幾何各驗證16 signed-Z inputs×16joint characters＝256精確等式，再重建全部16個輸出機率。全Z分布對phase錯誤不敏感，故不單靠均勻分布證明unitary；另八個完整generator-boundary證明保留。Terminal record依賴皆可在moment700後取得，但terminal classical processing／device-return seconds未校準，均null。未定義或量測intrinsically random trajectories的完整decoded-any-error。

## 執行、測試、計時與可重現快照

[protocol](../results/native_graphstate_2026-12-07/protocol.json)／freeze固定程式、source、DAG分解、layout／resources、seed、全部basis／output characters、fault-support與停止規則；`candidate_freeze.json`在任何physical compile前固定全部27個候選×basis records的完整plan／paths／graph／flows。只對exact graph／basis／flows／frame／source／target相同者共享proof，每個alias仍有自己的完整timeline與source macro ledger。總共 **{counts.get('physical_compile',0)}新ideal compilations／{counts.get('source_phase',0)}研究phase／{counts.get('basis_structural_scan',0)}研究structural scans／{counts.get('full_original_distribution',0)}完整原應用distribution**，不是27次新physical compile。跨v1＋完成批總4次新native routes（default1＋完整source的三控制），2次exact reuse不重複計新執行。

**初次394項完整regression通過（302.27秒）**；另8個independent exact-replay adapter檢查通過（0.78秒）。分段封存後，移除本輪raw再跑完整suite：**407項通過**，包含5項分段重組／損毀／保留既有不同檔案測試，證明舊CI不依賴本輪raw。兩次suite與獨立重播的計時分帳。獨立重播完成{v['candidate_basis_records']}個records、{v['unique_exact_phase_proofs']}個互異signed-phase proofs、{v['structural_scans']}次fault scans、{v['full_original_distribution_checks']}次full-distribution checks，0newroute／compile／shots；使用已知complete stabilizer flows／GF2精確消去核對相同signed predicates，沒有把legacy 2^-256 per-call checker標籤當作這次exact replay的實際呼叫。先前一份existing circuit的exact preflight另帳1次，2.8374秒，沒有重做routing／compile／scan。這是已知代數的獨立資格驗證，不是新decoder／scorer或novelty。

研究每階段純wall elapsed立即寫journal並fsync後才寫其他artifact，計時合計如下（秒）。舊default／Author routing原計時留在停止批及reuse sidecar，新run不補作新routing秒數；scorer／front-state在各native record另列。部分physical資格與software suite同時執行，單次wall計時不是exclusive-core／公平CPU比較，5 evaluation calls也不是等CPU證據。

| 階段 | 本完成批 elapsed秒數總和 |
|---|---:|
{timing}

Archive含 **{nraw}份完整raw**，SHA-256 `{archive['sha256']}`；[分段快照manifest](../results/native_graphstate_2026-12-07/archive_parts.json)／[重組工具](../results/native_graphstate_2026-12-07/restore_snapshot.py)／artifact hashes／source與plan／程式／profile／ideal hashes／runtime capsule皆可追溯。研究 **0 new shots、μ=0**；兩次軟體suite共1,098sample calls／35,624p0或確定性樣本／0stochastic-noise samples。Noise／decoder／counts／CI／noisy／DEM hashes=null，MC／decode未執行。舊131 frozen runtime與原31archive entries保留，held-out policy hash不變；組員分支／簡報／secondary DEM線未動。

## 家族、支援分母與原文版本

整個MQT graph-state generator家族（其他n／degree／seed也包括）固定development，不因這個來源剛加入就稱held-out；與reserved Qiskit `random_clifford_circuit` generator分開，但不宣稱此4q來源提供獨立跨家族效果證據。[family split](../benchmarks/POST_REPORT_FAMILY_SPLIT_2026-12-07_NATIVE.json) 保留舊reserved policy的hash、禁止取樣與未凍結評估狀態。必要原方法／公平CPU budgets、完整benchmark與T／feedback支援門檻仍保留。Active actual-native支援分母由舊8來源＋MQT graphstate變9：3份完整ideal/readout資格、4份frontend admitted；[分母表](../benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-07.json) 不改寫其他adapter／歷史來源的結果。Raw source中繼承的舊homogeneous-profile intake flags與SCMR zero-duration `model`只屬舊audit／原生投影，不能拿來替代本輪physical事件時間；scope sidecar另列。

| 原文／artifact精確版本 | 相關方法、重疊與未確認 |
|---|---|
| [DASCOT2311.18042v3](https://arxiv.org/pdf/2311.18042v3) §4.3、Alg3；wisq97c12a5 | 原criticality／順序搜尋／Dijkstra沿用。本文的full-source backend與order controls不是重新發明dependency-aware routing，也未完成全篇benchmark重現 |
| [O3LS2604.15099v1](https://arxiv.org/html/2604.15099v1) III-C、Alg2 | 位置／方向與patch操作時間排程已有先例；本文未重現O3LS完整artifact或宣稱首創 |
| [Hamada2401.15829v6](https://arxiv.org/html/2401.15829v6) §3.5 | lookahead與3D路徑／kink已有先例；舊部分kernel controls不代表必要原方法公平比較完成 |
| [Litinski1808.02892v3](https://arxiv.org/html/1808.02892v3) rules／AppendixA | 重讀patch操作與時間定義；文中step與d cycles只是粗略對應，不能套成本文Stim TICK或固定ns |
| [MQT Bench2204.13719v3](https://arxiv.org/abs/2204.13719v3)，Quantum7,1062(2023) | 原benchmark工具引用；精確generator pinned b57dd56，不冒充2023版本artifact。Abstract／版本及官方citation核對；本輪該paper HTML／PDF重取失敗，generator原碼完整讀取 |
| [Stim2103.02202v3](https://arxiv.org/abs/2103.02202v3)；[TQEC50fa221](https://github.com/tqec/tqec/tree/50fa2210597632a79bd266b56a5fb8d9b00747bb) | 已知stabilizer／compiler工具；zero-observable API與完整flow algebra為資格adapter，不是新protocol／decoder。其餘近期方法未比較部分沿用既有literature ledger，不以未找到文獻當首創 |

下一輪先用來源DAG及已宣告的backend操作時鐘排除已達下界的縮時案例，再接真正有不同合法完整makespan的公開來源或必要gate-support；freeze來源家族、候選、resources與search／CPU預算後才做方法比較。保持本次resource較好候選及Author不刪，μ0，不重啟DEM／noisy pilot、不做PPT／Appendix、不聯絡任何人。

冷啟動／快照／重播見 [結果README](../results/native_graphstate_2026-12-07/README_ZH.md)。
'''
    (ROOT/'docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md').write_text(doc)
    update=f'''# 完整 graph-state 的兩份原生幾何：資源改善與時間下界

本輪固定MQT Bench b57dd56 generator(4,degree2,seed1)，完整4H／4CZ／barrier／4readouts全部保留；精確CZ三步展開為12H／4CX／barrier／4readouts，21implementation events連回13原source IDs與全部macro／classical dependencies。原wisq97c12a5 driver／enumeration-SA／criticality／Dijkstra及既有小patch沿用，default unit-time hash重現。

事前固定Author／native升冪／降冪三控制，實際保留兩份互異完整幾何；升冪與Author exact duplicate不算獨立成果。降冪的四CX ancilla路徑面數60→44（−26.67%），middle pair仍並行，總contact bends皆20；同一CX長度17／相同端口但bends4→8，stage仍63moments，故不給L-turn任意時間或預設權重。三者SCMR3／Hlayers7／30block-z／699TICK／700moments，皆達到固定分解／macroDAG／backend時鐘的700critical-path下界。採納完整來源支援與較少資源的幾何參考，停止此4q來源的縮時調參；不是scheduler makespan收益或全域協議最優。

原應用四輸出均勻分布（16字串各1/16），deterministic rank0不代表沒有輸出。v1在correlation finder拒絕空rank時、任何physical compile前停止，146檔runtime／raw／failure保留；確認source＋backend皆rank0後，使用作者既有observables=[] API保留全部physical measurements。Exact reuse原兩次route，另兩控制新做，來源／seed／layout不換。

兩份完整幾何各九boundary cases，覆蓋全部8個source X/Z generators與原始四輸出的256exact characters；八個nonempty basis各局部fault-support距離3通過，原rank0距離null不冒充decoded-any-error。{counts.get('physical_compile',0)}新ideal compiles／{counts.get('source_phase',0)}研究phase／{counts.get('basis_structural_scan',0)}研究scans，27records中9exact aliases；跨兩批總4新native routes。初次394完整測試＋8exact-replay checks、分段後冷啟動407完整測試通過，{v['candidate_basis_records']}records的獨立exact重播全部通過；phase／structural／distribution及所有計時分帳。{nraw}raw檔與停止capsule／source／plan／profile／ideal hashes封存，old131runtime／31archive entries不變。

四條data完整存活700moments／2800patch·moments，protected idle1372；全部中間footprints／slices與source output record依賴保留。原生board11×11與共同coordinate catalogue固定可核對，不冒充真晶片cap；各candidate及無cap／較好並行版本不刪。τ／QEC／ns／terminal classical wall latency=null。

所有MQT graph-state relatives固定development，reserved Qiskit held-out仍sealed。Active actual-native profile原8＋新source共9分母（完整ideal/readout3／frontend4），舊其他adapter與T／feedback拒絕來源不改寫。下一步先要求來源有backend時間slack／不同合法makespan，或補必要gate支援，再freeze家族／resources／search-CPU budgets；不在已達下界的來源調seed／weights。

研究 **0 new shots、μ0**；兩次軟體suite另35,624 p0／確定性樣本、0stochastic-noise samples。無新noise／DEM成本／pilot，noisy／DEM hashes／counts／CI=null；未修改簡報、未合併組員分支或聯絡任何人。原文版本／已知重疊與未確認artifact清楚記錄。

[完整方法／原文／時間與資源表](../NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [raw／重播](../../results/native_graphstate_2026-12-07/README_ZH.md)
'''
    (ROOT/'docs/updates/2026-12-07-native-graphstate.md').write_text(update)
    readme=f'''# 完整公開 graph-state／原生候選與原始隨機讀出

[完整方法／原文／採納判定](../../docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md) · [原生幾何](../../figures/native_graphstate_geometry_2026-12-07.svg) · [完整事件時間](../../figures/native_graphstate_timeline_2026-12-07.svg)

完整固定MQT generator(4,degree2,seed1)保留13原操作／4輸出；CZ逐項H-CX-H展開為21implementation events，不取消12H，保留每個macro predecessor與original source ID。Native wisq97c12a5原driver／enumeration-SA／criticality／Dijkstra及既有observer／port-state patch不改；default hs4 hash重現。三控制全保留，其中兩份互異幾何通過完整source／readout資格；Author與升冪exact duplicate不算獨立source。SCMR3／Hlayers7／30block-z／699TICK／700emitted moments；τ／QEC／ns／terminal classical wall seconds均null。所有data完整lifetime2800patch·moments，protected idle1372。

- [admission freeze](admission_freeze.json)先固定source參數／三控制，之後 [protocol](protocol.json)／[freeze](freeze.json)固定程式、model、完整source／DAG、seed、九個bases及原四輸出的全部characters、fault support／停止規則。Raw `candidate_freeze.json`在任何compile前固定27個candidate×basis records的完整paths／plans／graphs／flows。
- [summary](summary.json)／[27 records](completed_cases.json)：{counts.get('physical_compile',0)}unique新ideal compiles、{counts.get('source_phase',0)}phase、{counts.get('basis_structural_scan',0)}scans、{counts.get('full_original_distribution',0)}full joint distributions。九組boundary是八個source generators＋原應用，不是九個workloads。八個nonempty basis各局部fault-support距離3；original_z rank0沒有deterministic-error observable，distance=null，原四輸出完整16字串各1/16與256exact characters通過。
- [analysis](analysis.json)／[重播腳本](analyze.py)：三個candidate的source／geometry／data waiting／full-footprint資源帳與全部output record依賴；60→44ancilla path faces、bends總20不變。每個source／macro依賴與所有中間XY／graph／slices都保留。Profile-bound critical path恰為700，停止此來源的縮時調參；較少geometry資源的candidate保留。
- [全部raw ZIP分段manifest](archive_parts.json)／[重組工具](restore_snapshot.py)／[artifact hashes](artifact_hashes.json)：{nraw}檔，包括frozen runtime、完整program／原native trials／三個native records與plans、九cases×三控制的ideal／meta／slices／timeline／原source event ledgers、phase／distance／完整readout／signature catalogues與exact aliases。
- [停止v1](../native_graphstate_stopped_v1_2026-12-07/README_ZH.md)：convenience correlation finder拒絕rank0時在physical compile前停下，146檔及2routes／9graph lowerings保留；修正只用作者已有empty-observable compiler API，原兩route按hash／AST exact reuse，另兩控制新做，總4routes，沒有seed／geometry rescue。
- [journal](journal.jsonl)／[分階段計時](timing.json)：每次純elapsed立即fsync，routing／scorer／front-state／lowering／graph／compile／phase／distribution／fault scan分開。Reuse seconds=null、舊timing在停止批與sidecars保留。部分physical資格與software suite重疊，不作exclusive-core／公平CPU比較，evaluation calls不是CPU budget。
- [完整tests](full_test_log.txt)／[software sampler accounting](suite_execution.json)：初次394passed，另 [8個exact-replay tests](exact_replay_test_log.txt)通過；[冷啟動407tests](cold_test_log.txt)含5項transport tests通過。[第二次suite帳](cold_suite_execution.json)與初次分開，兩批共1,098sampler calls／35,624p0或確定性軟體樣本／0stochastic-noise samples與研究0shots分帳。
- [獨立exact重播](verification_exact.json)／[log](verification_exact_log.txt)：27records全通過、18互異exact phase predicates／16scans／2full distributions，0新route／compile／shots。使用已凍結的stabilizer-flow／GF2實作，與主研究的randomized signed-flow baseline不同；legacy 2^-256標籤不當本次呼叫。另 [單一existing circuit preflight](exact_preflight.json)1次，2.8374秒，0新compile／scan／distribution／samples。
- [time profile](time_profile.json)／[scope](adapter_scope.json)／[preservation](preservation.json)：profile／source／plan／ideal／runtime／raw hashes可追；舊homogeneous intake flags／SCMR zero-duration標籤及parse-time fronts保留作舊層次metadata，實際DAG一律使用original_operations／operations的predecessors，physical clocks以本輪events為準。

發布時大型blob傳輸失敗，CLI亦沒有push憑證；因此只將同一ZIP切為7段，原ZIP SHA-256與1184raw bytes完全不變。Legacy manifest保留32份（原31＋停止v1），本輪multipart另1份，共33個logical snapshots／5704raw records。`restore_results.py`還原legacy後，以下`restore_snapshot.py`逐段／整體驗證再無損重組；拒絕覆寫任何不同的既有檔案。[實際傳輸紀錄](publication_transport.json)／[冷重組核對](cold_multipart_restore_log.txt)保留；單一ZIP是本機重組輸出，不需另外下載。

冷啟動使用Python3.12.16及固定requirements：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-lock.txt
.venv/bin/python restore_results.py
.venv/bin/python results/native_graphstate_2026-12-07/restore_snapshot.py
.venv/bin/python results/native_graphstate_2026-12-07/verify_exact.py
.venv/bin/python results/native_graphstate_2026-12-07/analyze.py --verify
.venv/bin/python results/native_graphstate_2026-12-07/plot.py
```

主研究的原signed-flow checker也保留在 `run_native_graphstate.py verify`；它對數千flows的每案檢查較慢，本輪獨立完整重播實際執行上列exact入口，不另稱執行過原慢入口。原方法與新exact verifier的8項小型signed／random／entangled predicate對照另外通過。

**研究0 new shots、μ0**，無新noisy／DEM／MC／decoder或risk成本；counts／CI／noise／decoder／noisy／DEM hashes=null。整個MQT graphstate family固定development，reserved Qiskit held-out不開封，未開始performance-evaluation freeze。保留全部舊結果／原方法比較／T與feedback分母、組員分支與簡報，不加L-turn預設權重或新hs4變體。
'''
    (OUT/'README_ZH.md').write_text(readme)
    support=json.loads((ROOT/'benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-06.json').read_text())
    support['denominator']=9
    support['records'].append(dict(path='benchmarks/public_2026-12-07/mqt/graphstate_n4_d2_s1.qasm',source_sha256=p['original_source_sha256'],
        frontend='complete_admitted_with_exact_cz_expansion',original_operation_counts=p['original_operation_counts'],
        expanded_operation_counts=p['operation_counts'],native_ideal_full_readout='qualified_in_this_increment',
        decoded_any_error_qualified=False,evidence='results/native_graphstate_2026-12-07/summary.json'))
    support['scope']='Declared active actual-native support corpus:old8+one complete MQT graph-state generator instance. Original7 QASMBench,T/feedback rejects,all historical other-adapter evidence and full42-source screen remain unchanged. This9-source table is not a replacement for the42-source intake or generic CZ/frontend support.'
    (ROOT/'benchmarks/NATIVE_FULL_SOURCE_SUPPORT_2026-12-07.json').write_text(json.dumps(support,indent=2)+'\n')
    status='''**12/07主線增量：**[完整graph-state的原生幾何與時間下界](NATIVE_GRAPHSTATE_2026-12-07_ZH.md)保留13原操作／4輸出，以21個完整CZ/H/CX/readout events連回原macro DAG。三個預先固定native-order controls保留兩份資格化幾何：ancilla path faces60→44、總bends20皆同，makespan699TICK／700moments皆達固定profile下界。18新ideal compiles／18phase／16scans與27records獨立exact重播通過；rank0原四輸出16字串各1/16，另外八bases完整驗證全部X/Z generators，距離只對nonempty basis限定為3。初次394tests＋8focused checks、冷啟動407tests通過；v1在compile前停止及2route exact reuse保留，總4新native routes。採納完整CZ／rank0 readout支援與資源較少候選，停止此4q來源的縮時／L-turn／seed調參。下一步先要求完整來源有backend時間slack／不同合法makespan，或補必要gate支援，再凍結family／resources／search-CPU budget。研究0newshots／μ0，τ／QEC／ns／terminal classical latency null；held-out與secondary封存，舊結果／組員／簡報保留。'''
    direction=ROOT/'docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md';text=direction.read_text()
    text=re.sub(r'\*\*12/07主線增量：\*\*[^\n]*\n\n','',text,count=1)
    direction.write_text(text.replace('## 新的主問題\n\n','## 新的主問題\n\n'+status+'\n\n',1))
    plan=ROOT/'docs/POST_REPORT_RESEARCH_PLAN_2026-11-16_ZH.md';text=plan.read_text()
    text=re.sub(r'\*\*12/07主線增量：\*\*[^\n]*\n\n','',text,count=1)
    plan.write_text(text.replace('**12/06主線增量：**',status+'\n\n**12/06主線增量：**',1))
    agents=ROOT/'AGENTS.md';text=agents.read_text()
    text=re.sub(r'^## Complete native graph-state geometry and rank-zero readouts \(2026-12-07\)\n.*?(?=^## |\Z)','',text,count=1,flags=re.S|re.M)
    paragraph='''## Complete native graph-state geometry and rank-zero readouts (2026-12-07)

Read `docs/NATIVE_GRAPHSTATE_2026-12-07_ZH.md`. Full pinned MQT graphstate(4,degree2,seed1) preserves13original H/CZ/barrier/readout events/4outputs;21exact H-CX-H implementation events retain12H and all macro dependencies. Native original search/patch/default hash retained;ascending/descending are tested-order structural controls,NOT Author+Two or new scorers/equalCPU.3records yield2complete geometries;ancilla path faces60->44,bends20same,CX(0,3)length17same/bends4->8/stage63same.699TICK/700moments/30block-z/7Hlayers achieve exact fixed-profile DAG bound700;STOP tuning this4q source,seeds,L-turn/time weights. Adopt full-source/CZ/rank0-output interface and lower-resource geometry,not makespan gain/novelty.18unique new ideal compiles/18phase/16basis scans;27records incl9exact aliases.8basis cases cover8XZ generators,rank1 distance3 scoped only;original_z rank0 fully preserves4uniform outputs16strings1/16,256joint chars per geometry,distance/error basis null.Initial394regression+8exact-replay checks and cold407tests pass;independent exact replay27records/18phase predicates/16scans/2distributions,0route/compile/shots;preflight1 separately. V1 stopped precompile on convenience finder rank0;146files/runtime/raw frozen,2routes exact reused,2other controls fresh,total4routes. Old131runtime/31archive entries intact.0research shots/mu0;two suites total software35624p0-or-deterministic samples separate,0stochastic noise;no newDEM/noisy/MC/decoder. Full data2800patch-moments/1372idle;all footprints/slices/records retained,terminal classical/tau/QEC/ns null. Active source corpus9(physical3/frontend4),other adapters/42-source intake/T-feedback rejections preserved. Entire MQTgraphstate family development;reserved Qiskit sealed. NEXT complete public source with actual timing slack/distinct legal makespans or necessary gate support;freeze family/resources/search-CPU budgets before comparison. No more hs4/LPN/this4q tuning,peer merge/contact/slides or secondary work.

'''
    agents.write_text(text.replace('# Research continuity\n\n','# Research continuity\n\n'+paragraph,1))
    print('Wrote verified method/update/README/support ledger and continuity status')


if __name__=='__main__':write()
