# plan1202獨立審查紀錄

[完整繁中評估](../../docs/PEER_PLAN1202_REVIEW_2026-12-02_ZH.md)。固定peer `6e311db5b41d98be59c12f4528af4f98a4e22f75`，未修改其tracked files。此目錄是獨立模型重播，不是新FT benchmark或held-out結果。

- [protocol](protocol.json)／[freeze](freeze.json)：執行前peer所有clean檔案及review程式hash、Python3.12.16／stdlib、10×4×5呼叫與停止規則。
- [summary](summary.json)／[replay log](replay_log.txt)：200次模型重播，40組合ticks與5次非timing結構全部重現。完成全部「已解析routable IDs」不等於完整來源資格。
- [raw ZIP](model_replay_raw.zip)：200份完整schedules／snapshots／timings＋counterexamples，SHA256 `51c040ad46c2546c70b5c9eeff8579b124f868c5fed778ca9b7204095b03309d`。
- [input guard patch](../../patches/peer-plan1202-input-guard-v1.patch)／[9項驗證](input_guard_validation.json)：在temporary copy測試，未改原branch；遇未支持來源會拒絕，未新增FT支援。
- [snapshot](snapshot.json)：publication所有檔案hash；snapshot本身由包含它的Git tree辨識。原始[artifact hashes](artifact_hashes.json)只涵蓋原批次輸出，後加的guard／文件不改原freeze。

重播使用Python3.12與標準函式庫，無第三方依賴；會新增200次抽象scheduler呼叫＋1次預期失敗的probe，無native routing、physical compile、sampler／decode：

```bash
git worktree add --detach ../reviews/plan1202-replay 6e311db5b41d98be59c12f4528af4f98a4e22f75
python3.12 -B review_plan1202.py --peer ../reviews/plan1202-replay --output results/plan1202_fresh_review
python3.12 -B results/plan1202_peer_review_2026-12-02/validate_input_guard.py --peer ../reviews/plan1202-replay
```

fresh output目錄必須不存在，避免覆蓋。原批次模型calls200，另1失敗probe與9個guard checks分帳；**0 new shots、μ=0、0 physical compiles**。CPU-budget／phase／distance／FT operation timeline未由此審查補齊。
