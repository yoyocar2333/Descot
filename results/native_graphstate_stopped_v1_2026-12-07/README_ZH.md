# Rank-0 correlation finder 的停止紀錄

此 v1 已停止，原 protocol／freeze／runtime／raw／journal／failure 全保留，不覆寫為成功。

實際完成：1 default hs4 hash route、1 完整 graph-state Author route、9 個完整 boundary graphs 的 lowering。接著原始全 Z readout 的 deterministic correlation rank=0，固定 TQEC50fa221 的 `BlockGraph.find_correlation_surfaces()` convenience API 明確拒絕空清單。**尚未進入 physical compile／source-phase／structural scan／sampler，研究0 new shots。**

已將146份停止檔案（含凍結 runtime）封存於 [ZIP](../../archives/native_graphstate_stopped_v1_2026-12-07.zip)，[原檔雜湊](stopped_manifest.json)／[failure](failure.json)／[逐階段 journal](journal.jsonl) 可核對。停止前兩次 route 的原純計時保留，不能補算為新 run 的新 routing 時間。

[後續完整資格目錄](../native_graphstate_2026-12-07/README_ZH.md) 只修正明確的 rank0 介面：逐項確認原 source 全輸出沒有非平凡 deterministic character，再由 backend 的 underlying ZX finder 確認空 rank；使用作者 documented `compile_block_graph(observables=[])` 入口。保留全部四個 physical readouts／records，而非刪掉它們或換成 deterministic parity。其他八個完整 generator bases仍要通過原 source phase／位置與宣告 fault-support 資格。

兩份已完成 native records 只在 source program／layout／native bytes、所有原 graph-state functions AST 完全相同時 exact reuse，原 native criticality／seed／path不變；另外兩個事前固定 native-order controls 新做。沒有改 seed、換來源、加 cap、刪較好並行候選，沒有新 noise／DEM／decoder 或 slides，μ=0。
