# 同學 T-gate 雙分支內容：採納幾何／距離證書，T 注入語意待補

**判定：部分採納。** 同學提供的兩份TQEC幾何、Stim raw、距離證書與可視化確實可重現；但目前程式**沒有實作所宣稱的magic-state T注入與依量測S校正**。可將成功的編碼幾何與指定fault-set距離3寫入報告；不能把它改稱完整T gate／完整應用FT支持。原分支與全部raw保留，不直接合併為主線T backend。

## 固定版本與實測

審查 [exp/xz-aware-tactical9e2e9a0de9782477860b66b6e8eed539fea8edef](https://github.com/yoyocar2333/Descot/tree/9e2e9a0de9782477860b66b6e8eed539fea8edef)。實際腳本位於 **`t_gate_qualification_2026-12-09/run_t_gate_qualification.py`**，其summary還多一層`results/t_gate_qualification_2026-12-09/`，不是branch根目錄的同名路徑。16份新增檔案的原路徑／bytes／SHA256見[manifest](source_manifest.json)；保留腳本、summary、兩raw／cert／gzip catalog的逐byte副本，較大的visuals以固定commit連結及hash引用。

本輪使用Python3.12.16、主線固定依賴、TQEC **50fa2210597632a79bd266b56a5fb8d9b00747bb**、Stim1.16.0、`FIXED_BULK_CONVENTION`、k1。原腳本import後只呼叫原graph builder及compiler，不呼叫其main／visual exporter，沒有改geometry或找另一組參數。

| 同學原ID | Stim TICK | physical qubit indices | detectors／observables | 故障通道 | 重算距離 | 原電路hash／重編譯bytes／證書／完整catalog |
|---|---:|---:|---:|---:|---:|---|
| `t_gate_outcome0_direct` | 62 | 109 | 192／1 | 30,990 | 3 | 全部精確一致 |
| `t_gate_outcome1_s_corrected` | 90 | 109 | 224／1 | 41,801 | 3 | 全部精確一致 |

原SHA256各為 `8a3b713a0100cb6bc29c265895de0f1a5425d35ac0d1235717acb753eb5f337b` 與 `1334ae825cc7557039a7aef6de2d9b215d33458c812e631a0591686bd45f9b4d`。兩次新physical重編譯逐byte對上，沒有用別的basis替換raw以求distance3。原certify在各自原crosscheck ticks重算各一次，全部欄位與gzip展開後每個signature／multiplicity／witness都對上；相同hash的新compile exact-reuse這兩份證書，不重複算成四次scan。

本輪純physical compile wall約1.125031s／1.284741s，certificate scan約0.057487s／0.072088s；同學summary的5.771621s／5.839591s屬其原執行，保留不覆寫。兩台／兩次環境的wall time不是速度改善比較，也不是助教TA time step。Routing與scorer0；graph建構／compile、certificate scan分開記錄。原label裡的outcome0/1尚未成為真量測branch，62／90不可拿來當T gate的雙分支runtime模型。

## T 閘結論為何不能直接採納

1. **`factory_magic_prep` 是label，未提供magic state。** 兩graph所有cube都是一般`ZXCube`（XZZ／ZXZ／ZXX），ZX phases全0。產出的電路只用R／RX、CX／CZ、M／MX，第二份另多H；不存在非Clifford外部state、準備操作或宣告的ideal magic resource。只把XZZ取名magic不會得到 \(|A\rangle=(|0\rangle+e^{i\pi/4}|1\rangle)/\sqrt2\)。其Bloch向量應為 \((1/\sqrt2,1/\sqrt2,0)\)，不能由這裡的穩定子準備得到。
2. **S與H的作用不同。** `with_s_correction=True`只多一段Hadamard pipe與對偶basis讀出；生成的physical raw有H、沒有S／S†或Y-basis操作。`ZXCube.from_str('ZXZ')`指定牆型，不等於S gate。S使X→Y，H使X→Z；目前沒有同固定邏輯basis的channel／frame證明，不能用換讀出basis讓一個deterministic parity成立，就當作完成S校正。
3. **不是依outcome取分支。** 兩graph的`has_conditional_cubes=False`，raw沒有任何measurement-record-controlled operation；`rec[...]`只出現在detector／observable annotations。腳本用編譯前Python boolean選兩圖，沒有指明哪個parity是注入outcome、選取／postselect outcome0或1、驗證branch probability或記錄後續classical dependencies。獨立branch編譯本來可以作條件協議的驗證方式，但這裡缺少它們與同一instrument的連結。
4. **沒有任意data input／output channel。** 兩graph的`num_ports=0`，實際是固定準備到終端讀出的封閉穩定子實驗。現有證書對一個既定observable的fault sensitivity成立，未比對任意輸入下 \(T\rho T^\dagger\) 的完整作用。把距離3與幾何編譯成功合起來，仍不能補上這項語意證明。
5. **距離證書範圍本身排除了magic-state faults。** 主線`native_fault_distance.PROFILE`明寫不含magic states；reader只接受R／RX、H／Paulis、CX／CZ、M／MX等固定Clifford域，不支持S／條件式校正／非Clifford注入的一般fault propagation。它的結果是「指定basis與local-Pauli support下exact distance3」，不是T注入、factory品質或全輸出decoded error的證明。

這不是說「Stim不能直接放T，所以任何T gadget都不能驗證」：若明確把理想magic state當外部resource、另外證明完整branch邏輯作用，再對實際Clifford骨架與資源錯誤建立正確的qualification，可以分層驗證。這份程式目前還沒有該resource／process contract。

另外，peer commit本身**沒有**根目錄`native_fault_distance.py`，因此僅下載該分支未必能import原腳本。這輪明確使用主線20a8212的validator，SHA256 `ec7fdbb1f8dfce196fdb1b232f508496160d222e74646bddda6562f47845c021`；它確實重現所有原證書，但無法只憑同一PROFILE id倒推同學當時用的程式bytes。完整環境／runtime hashes見[protocol](protocol.json)。

## 可以直接放進研究報告的文字

> 組員新增兩份可編譯的lattice-surgery穩定子幾何與3D／Stim可視化。固定TQEC50fa221、Stim1.16.0與k1後，兩份原始電路逐byte重現，分別為62與90 Stim TICK、109個physical qubit indices；在主線宣告的local-Pauli fault support與單一observable下，窮舉30,990與41,801個故障通道，重現exact distance3。這完成幾何與局部故障證書的可重現展示；magic-state resource、T注入完整branch作用及量測依賴S校正仍是下一個gate-support門檻。

採納：原幾何／可視化／原raw、可重現compile入口與distance證據。優化：下游報表保留原ID供hash對照，展示名稱改稱「direct stabilizer geometry」／「Hadamard-boundary stabilizer geometry」；將**理想T語意、分支／classical連線、physical編碼與fault證書分欄驗收**。未通過的T支持不併入physical分母；TA模型仍2／7、既有native physical仍3／10、μ0。

## 下一版最小可驗收增量

- 固定真正的外部 \(|A\rangle\) 或其已驗證編碼／準備協議，宣告供應、錯誤與空間成本；保留任意data輸入與同basis輸出contract。
- 明確列出注入measurement的logical parity／raw rec IDs、0/1 outcome和branch Kraus operators；對兩branch作process檢查並驗證它們合成預期T channel。
- 使用有理想作用依據的真正S／等價Clifford frame更新或Y-basis協議；把outcome與後續event依賴相連。frame修正須一併作用於後續gate／原始讀出，不能只改basis名稱。
- 才對完整實作制定能涵蓋magic-resource／注入／校正的fault qualification。保留目前兩份骨架證書作子元件證據，不能靠換label直接升格。之後才接完整含T應用，不只單gadget。

[獨立邏輯參考式](reference_injection_spec.json)使用一個標準等價CNOT注入spec：\(K_0=T/\sqrt2\)、\(K_1=e^{i\pi/4}T^\dagger/\sqrt2\)、\(S K_1=e^{i\pi/4}T/\sqrt2\)。六個Pauli eigenstates×兩branch共12個小矩陣檢查通過，另外顯示S／H不同。**這12項是期望協議的參考檢查，不是同學physical circuit的T正確性測試**，也未將其原ZZ geometry換成此CNOT spec來補造成功。

若沿用同學註解裡的ZZ注入，還需追蹤magic patch的X量測bit。另一份run後[ZZ期望spec](zz_reference_spec.json)明列ZZ parity bit \(p\) 與magic-X bit \(b\)，以 \(S^pZ^b\) 校正後，四個raw branches都等於T作用（容許global phase），各機率1/4；六輸入×四枝24項小矩陣檢查通過。兩個「是否S」branches可以作高層摘要，但不可漏掉另一個Pauli byproduct bit。**這24項同樣只定義下一版應驗收的協議，不是重建／補上原raw未提供的T操作。**

## 重播與記帳

```bash
# 核對交付hash與graph／gate／邏輯參考inventory，0compile／0scan／0shots
.venv/bin/python reviews/peer_t_2026-12-09/verify.py

# 另重算兩份既有certificate／catalog，0compile／0routing／0shots
.venv/bin/python reviews/peer_t_2026-12-09/verify.py --rescan
```

`check.py prepare/run`是原審查執行器，只能在新審查目錄／設計使用；保留現有freeze／journal／raw，不重跑覆寫。只讀reader是run後新增，與全部交付內容由SNAPSHOT／Git固定。較大的原互動圖請看[固定peer visuals](https://github.com/yoyocar2333/Descot/tree/9e2e9a0de9782477860b66b6e8eed539fea8edef/t_gate_qualification_2026-12-09/results/t_gate_qualification_2026-12-09/visuals)。

本輪主執行 **2 physical重編譯、2 deterministic certificate scans**；只讀獨立重播另做2次certificate scans，全輪共4次。**0 routing／Monte Carlo／decode、0 new shots、0 noisy／DEM pilot，μ0**。5項新契約先通過；[完整suite439項一次通過](tests.log)（307.07s）。兩次獨立certificate rescans與只讀inventory／reference重播通過，見[checks](checks.json)／[SNAPSHOT](SNAPSHOT.json)。舊raw／runtime／同學分支／showcase／已交簡報保留；報告段落在本Markdown，未自動製作或修改PPT。

## 原始參考

- [Stim官方README](https://github.com/quantumlib/Stim/blob/main/README.md?plain=1)，limitations：stabilizer範圍、非Clifford與feedback限制。此頁main為本輪讀取；實際執行版固定1.16.0。結論同時由實際raw gate inventory與pinned code支持，不單憑文件猜測。
- TQEC固定50fa221的`computation/cube.py`、`pipe.py`、`interop/pyzx/positioned.py`：本輪直接讀已安裝原碼並凍結hash；ZXCube的三個字母是三方向牆basis，Hadamard pipe另有明確flag。此版本的conditional cube型別存在，peer graph沒有使用它。
- [Litinski1808.02892](https://www.physik.fu-berlin.de/en/einrichtungen/ag/ag-von-oppen/papers/1808_02892.pdf)：本輪成功讀取的是作者網站**v1，2018-08-08** PDF（不是前輪v3），magic-state consumption與Clifford correction段落；v3網頁重取失敗未冒稱重讀。已知注入公式與相位／Pauli作用不是本組新protocol。
