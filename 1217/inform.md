請立刻讀取 GitHub 分支 `research/2026-11-16-problem-driven` 底下的 `1217/` 資料夾（包含 `tactical_phase1_2026-12-16/`、`pdfs/` 與 `cnot2x2.html`、`circls_lturn_rules.html`、`viz_rotate_2tick.html`），更新你的知識庫並執行以下排程器升級任務：

【背景與原則】
這項擴充雖不在原訂計畫內，但我們不需要閉門造車提出多新穎的理論，而是必須跟上最新論文進度，將**真實可用、經 Stim + PyMatching (d=3/5) 驗證不掉碼距且不增加 LER** 的最新工具，直接納入我們現有的 DASCOT + 2-Step Lookahead 排程器，藉此打破原本「Rotation 3-Tick / CNOT 2-Tick」的硬限制。`1217/` 內所有論文重點皆已可視化且附帶可執行驗證碼，絕無造假、隨開隨用。

【請你立即執行的整合與改寫項目】
1. **將兩大新模組落實於 2-Step Lookahead 評估核心**：
   - **2-Tick Rotation**：參考 `viz_rotate_2tick.html` 與 `verify_primitives_stim.py`（Sequential / Balanced gradual corner movement），將合法且有鄰近空位的旋轉成本改寫為新模型，讓 2-Step Lookahead 能評估「先微調朝向、下一步接 1-Tick CNOT」的連續戰術。
   - **1-Tick CNOT + CircLS L-Turn 修正**：參考 `cnot2x2.html`、`circls_lturn_rules.html`、`KOVALQ_STIM_VERIFICATION.md` 與 `run_circls_lturn_verified.py`，當需要轉彎延伸或避障時，必須套用 CircLS 的 `seam=True`（`2d+2` 接縫欄）+ Convex 1 切角 + Concave 1 + Hook-Benign SE 規則，確保碼距維持 `d`。
2. **動態預留 `2×2` Ancilla 空間**：
   - 在排程器與資源鎖定邏輯中，必須為 1-Tick CNOT **動態預留相鄰的 `2×2` 空間**（以及必要時的直線延伸走廊），否則 CNOT 無法成功壓縮到 1 Tick。
3. **解除寫死座標，改成靈活排程（極重要）**：
   - `1217/tactical_phase1_2026-12-16/` 裡的 Stim 驗證腳本（如 `(2,0)+(0,2)` 等）是為了單點物理驗證而**寫死的測試座標**。請你務必將這些相對幾何關係（Control/Target 的 X/Z 邊界對齊、`2×2` Bell-Ancilla 六段交替邊界方向）**抽象化為座標無關的相對規則**，改成可套用在任意 placement 與動態路由的靈活排程器。

請先確認你已完整吸收 `1217/` 內的檔案並更新知識庫，接著列出你打算修改現有排程器的具體模組清單，我們這幾天就要直接跑完最終電路測試收尾。