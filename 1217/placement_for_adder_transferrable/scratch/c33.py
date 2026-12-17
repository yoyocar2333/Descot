from pathlib import Path
import re
import shutil
from google.colab import files

# 1. 建立標準化目錄結構
root_dir = Path("/content/ftqc_sparse_placements")
shutil.rmtree(root_dir, ignore_errors=True)
core_dir = root_dir / "core"
data_dir = root_dir / "data"
place_dir = root_dir / "placements"
raw_cells_dir = root_dir / "_recovered_cells"

for d in (core_dir, data_dir, place_dir, raw_cells_dir):
    d.mkdir(parents=True, exist_ok=True)
(core_dir / "__init__.py").write_text("# FTQC Sparse Zero-Rotation Core Package\n", encoding="utf-8")

# 2. 自動搜尋並召回所有依賴檔案 (preprocessor.py, scheduler.py, *.qasm, 以及散落的 .py)
search_roots = [Path("/content")]
required_targets = {
    "preprocessor.py": core_dir / "preprocessor.py",
    "scheduler.py": core_dir / "scheduler.py",
    "adder_n28_clifford_t.qasm": data_dir / "adder_n28_clifford_t.qasm",
}

print("=== [1/3] 正在掃描並召回依賴檔案 ===")
found_status = {}
for fname, dst_path in required_targets.items():
    matches = [p for p in Path("/content").rglob(fname) if root_dir not in p.parents]
    if matches:
        # 優先取最近修改的檔案
        src_path = max(matches, key=lambda p: p.stat().st_mtime)
        shutil.copy2(src_path, dst_path)
        found_status[fname] = f"已召回 <- {src_path}"
    else:
        found_status[fname] = "未在 /content 找到（請確認是否需重新上傳或掛載 Drive）"
    print(f"  - {fname}: {found_status[fname]}")

# 同時掃描 /content 下其他既有的 .py 檔案備份至 _recovered_cells/existing_py
existing_py_dir = raw_cells_dir / "existing_py"
existing_py_dir.mkdir(exist_ok=True)
for p in Path("/content").rglob("*.py"):
    if root_dir in p.parents or "sample_data" in str(p):
        continue
    if p.name not in required_targets:
        shutil.copy2(p, existing_py_dir / f"{p.parent.name}_{p.name}")

# 3. 從目前 Colab 記憶體的儲存格執行歷史 (In) 召回四種構型程式碼
print("\n=== [2/3] 正在從 Colab 儲存格歷史 (In) 召回四種構型程式碼 ===")
cell_history = globals().get("In", [])
print(f"  - 目前工作階段共有 {len(cell_history)} 個已執行儲存格紀錄")

# 依據輸出資料夾名稱與特徵關鍵字精準配對四種構型
CONFIG_PATTERNS = {
    "placement_2x2_baseline_48t.py": [r"verify_2x2_baseline48t", r"baseline48t"],
    "placement_2x2_alter01_44t.py": [r"verify_2x2_alter01aligned", r"alter01aligned", r"44t_best"],
    "placement_6x5_46t.py": [r"verify_6x5_46t", r"6x5"],
    "placement_2x1_46t.py": [r"verify_2x1_46t", r"verify_2x1"],
}

HEADER_TEMPLATE = '''"""
Auto-recovered standalone placement script: {script_name}
Architecture: Zero-Rotation Sparse Placement
"""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
CORE_DIR = ROOT_DIR / "core"
DATA_DIR = ROOT_DIR / "data"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

'''

recovered_counts = {}
for target_py, patterns in CONFIG_PATTERNS.items():
    matched_cells = []
    for idx, code in enumerate(cell_history):
        if not isinstance(code, str) or "CONFIG_PATTERNS" in code:
            continue
        if any(re.search(pat, code, re.IGNORECASE) for pat in patterns):
            matched_cells.append((idx, code))

    out_py = place_dir / target_py
    if matched_cells:
        # 取最後一次成功執行（最完整版）寫入目標 .py，其餘歷史版本備份到 _recovered_cells
        last_idx, last_code = matched_cells[-1]
        # 自動將硬編碼路徑替換為專案相對路徑
        cleaned_code = last_code.replace('Path("/content/clean_pure/clean")', "CORE_DIR")
        cleaned_code = cleaned_code.replace('Path("/content/adder_n28_clifford_t.qasm")', 'DATA_DIR / "adder_n28_clifford_t.qasm"')
        out_py.write_text(HEADER_TEMPLATE.format(script_name=target_py) + cleaned_code, encoding="utf-8")

        for c_idx, c_code in matched_cells:
            (raw_cells_dir / f"{out_py.stem}_cell_{c_idx:03d}.py").write_text(c_code, encoding="utf-8")
        recovered_counts[target_py] = f"成功還原 (取自 Cell [{last_idx}]，共找到 {len(matched_cells)} 個版本)"
    else:
        # 若當前 kernel 重啟過導致 In 為空，建立帶完整依賴掛載的標準骨架檔
        stub_code = (
            HEADER_TEMPLATE.format(script_name=target_py)
            + 'import preprocessor\nimport scheduler as orig_sched\n\n'
            + '# TODO: 若剛剛重啟過 Colab Runtime，請從左側或上方對應儲存格貼入此構型的放置函數\n'
            + 'if __name__ == "__main__":\n'
            + '    qasm_file = DATA_DIR / "adder_n28_clifford_t.qasm"\n'
            + '    print(f"Loaded dependencies for {__file__}, QASM exists: {qasm_file.exists()}")\n'
        )
        out_py.write_text(stub_code, encoding="utf-8")
        recovered_counts[target_py] = "已建立標準依賴骨架（當前 kernel In 歷史未命中，需補貼儲存格主體）"

    print(f"  - {target_py}: {recovered_counts[target_py]}")

# 4. 產生一鍵驗證執行入口 run_all_placements.py
runner_code = '''from pathlib import Path
import subprocess
import sys

PLACE_DIR = Path(__file__).resolve().parent / "placements"
SCRIPTS = [
    "placement_2x2_baseline_48t.py",
    "placement_2x2_alter01_44t.py",
    "placement_6x5_46t.py",
    "placement_2x1_46t.py",
]

if __name__ == "__main__":
    for s in SCRIPTS:
        sp = PLACE_DIR / s
        print(f"\\n==================== Running {s} ====================")
        subprocess.run([sys.executable, str(sp)], check=False)
'''
(root_dir / "run_all_placements.py").write_text(runner_code, encoding="utf-8")

# 5. 打包並觸發下載
zip_path = shutil.make_archive("/content/ftqc_sparse_placements", "zip", root_dir)
print(f"\n=== [3/3] 專案整理與打包完成 ===")
print(f"輸出路徑: {zip_path}")
files.download(zip_path)
