"""在本機資料夾重跑 Untitled0.ipynb 的儲存格 (僅改路徑 /content -> 本機工作目錄, 並以空殼取代 google.colab)。
用法: python run_cells.py <工作目錄名> <cell編號,...>
"""
import sys, os, shutil, types, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
name, cells = sys.argv[1], sys.argv[2].split(",")
W = ROOT / "scratch" / name
if W.exists():
    shutil.rmtree(W)
(W / "clean_pure" / "clean").mkdir(parents=True)
for f in ("scheduler.py", "preprocessor.py"):
    shutil.copy2(ROOT / f, W / "clean_pure" / "clean" / f)
shutil.copy2(ROOT / "adder_n28_clifford_t.qasm", W / "adder_n28_clifford_t.qasm")
shutil.copy2(ROOT / "adder_n28_clifford_t.qasm", W / "clean_pure" / "clean" / "adder_n28_clifford_t.qasm")

# google.colab 空殼
g = types.ModuleType("google"); c = types.ModuleType("google.colab"); fl = types.ModuleType("google.colab.files")
fl.download = lambda *a, **k: None
c.files = fl; g.colab = c
sys.modules.update({"google": g, "google.colab": c, "google.colab.files": fl})
import matplotlib; matplotlib.use("Agg")

os.chdir(W)
ns = {"__name__": "__main__"}
wp = str(W).replace("\\", "/")
for cn in cells:
    src = (ROOT / "scratch" / f"c{cn}.py").read_text(encoding="utf-8-sig")
    src = src.replace("/content", wp)
    print(f"\n######## 執行 notebook cell {cn} ########", flush=True)
    t = time.time()
    exec(compile(src, f"cell{cn}", "exec"), ns)
    print(f"######## cell {cn} 完成 {time.time()-t:.1f}s", flush=True)
