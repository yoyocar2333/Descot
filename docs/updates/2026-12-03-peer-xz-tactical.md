# 同學XZ-aware新版：20份模型結果重現，採局部介面對接

> **後續補件已收到：**dev分支eed8107的五份檔案已核對，原14例報表JSON／Markdown可重建；新增8模型全完成、6吻合2差異。下文保留55d85e4原快照的歷史缺件紀錄，最新判定見[補件更新](2026-12-03-peer-xz-supplements.md)，不再索取這五檔。

依使用者新連結，固定`exp/xz-aware-tactical`55d85e4，對照舊6e311db及主線b514361。X/Z orientation state、A*起終端口限制、idle pre-alignment與2×2 islands確有新增；先前端點未按basis過濾的缺口已補。現有10QASM×Compact／Throughput兩組共20份，全部grid／ticks／rotations／free/pure moves／turns／volume重現，端口方向無違規，parsed IDs與dependencies完整。

另重跑目前Pure2同compact的10個控制，全輪30模型calls，較早4次cat探索另計。Pure2有兩例達cap仍回傳：parallel_t完成45/64而回414；mixed_dense完成77/80而回510。新增`require_complete`拒絕缺失／重複／依賴違反後，5項guard測試及ZIP-only冷還原通過。這是新控制的反例，不斷言原報告Pure2以同樣原因失敗。

採納候選／state／trace對接方向；暫不整支merge或採用固定資源FT效能headline。Preprocessor逐byte未改，bell仍省略27條指令、hs4／cat／qec仍省略讀出；rotation／CX+free-move／T供應沒有backend閉環。14／14 Throughput與Pure2的tiles不同，38.8%是原表算術而非固定layout／CPU因果。缺四份QASM及`recycle/pure2_missing4.json`，不能完整重建14例報表；不重建猜測資料。

最小接口是完整source／outputs／classical IDs、resource／time-profile hashes、before／after state／完整tree與footprints，以及complete／missing／stop／budget記帳。先讓同學候選通過主線合格backend再計成本；未支持動作拒絕。0成本、理論下界及MiniFlash「無限制PBC」說法尚不能採用。主問題與原生DASCOT主線不改；不聯絡任何人、不建issue/comments／簡報。

Python3.12.16／stdlib only，**30模型重播＋4探索、5項測試、0 native DASCOT／physical compile／0 new shots，μ=0**。主線122份frozen runtime／25archives及peer worktree未改；本輪未重跑前次320項physical suite。完整source／30raw／config／missing分母與冷還原log均保存。

[採納判定與原文／原碼分析](../PEER_XZ_TACTICAL_REVIEW_2026-12-03_ZH.md) · [凍結快照／重播](../../reviews/xz_tactical_2026-12-03/README_ZH.md)。
