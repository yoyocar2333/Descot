# 三block-z move-rotation＋明示額外memory控制

本目錄是原native DASCOT的完整來源接線紀錄：wisq97c12a5、完整hs4全部32操作／4輸出、原seed1／參數／board11×11、兩組parallel CX不拆。新增q0 `(0,0)→(1,1)` 的identity boundary reorientation，physical0→1而source H-parity不變；sourceframe由完整source獨立追蹤。原unit-time hash再次對齊舊基準。

[protocol](protocol.json)／[freeze](freeze.json) 固定127份runtime／tests／lock、模型、source／paths／完整basis／停止規則。五件完整ideal／phase／位置與局部fault-set距離3通過，每件1,438,960通道；699TICK／700moments／30block-z／588site union，原636TICK仍較好。研究2新native routes／5ideal compiles／5phase／5structural scans，0 new shots、μ0。

[gallery原碼核對](gallery_provenance.json)及[逐cube／pipe重播](check_gallery.py)證明：這個三block-z模板＝固定TQEC `move_rotation` 的原生兩block版本＋一block straight output memory。它保留作明確padded控制，不當成不可避免的操作成本；[原生兩block完整資格](../native_reorientation_compact_2026-12-05/README_ZH.md)另列。既有CNOT first-turn lift及native criticality不改，不把已知gallery原語或已知Pauli傳播稱首創。

- [191檔完整raw ZIP](../../archives/native_reorientation_2026-12-05.zip)／[artifact hashes](artifact_hashes.json)：原生default／changed-state records、全source／plan／paths、五份ideal／meta／31slices／timeline／完整資格／distance／signature catalogues。
- [summary](summary.json)／[timing](timing.json)／[journal](journal.jsonl)：每階段純elapsed立即持久化，source／plan／schedule／graph／ideal hashes可追溯。Padded執行期間有軟體preflight，不當exclusive-core／公平CPU測試。
- [geometry replay](geometry_replay.json)：五份凍結graph／完整event timeline與raw hash獨立核對，0額外phase／structural calls；本輪compact五份full replay另列。
- [42-source intake](public_screen.json)／[source exposure](source_exposure.json)：完整解析／拒絕與保守development記錄，非新backend benchmark覆蓋。7份alphabet eligible不稱7份physical通過；不刪T／feedback／measurement。

冷啟動先用Python3.12.16及lock／`restore_results.py`；如需另做五份padded full phase／fault-certificate重播（本輪未將它算成執行過）：

```bash
.venv/bin/python run_native_reorientation.py verify
```

source intake可在乾淨QASMBench checkout357b942重播：

```bash
.venv/bin/python results/native_reorientation_2026-12-05/screen_public.py /path/to/QASMBench --verify results/native_reorientation_2026-12-05/public_screen.json
.venv/bin/python results/native_reorientation_2026-12-05/check_gallery.py
```

主研究無noise／DEM／decoder／sampling，τ／QEC rounds／ns均null。原地rotation／一般連續動作／其他初始方向的完整physical資格、T／feedback與真正競爭公開家族／公平budget尚未通過；不加L-turn常數或重調hs4種子。見[完整方法與判定](../../docs/NATIVE_REORIENTATION_2026-12-05_ZH.md)。
