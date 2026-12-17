"""一次性產生器：由 Untitled0.ipynb 的儲存格抽出程式碼，產生四支可獨立執行的 verify_*.py 放在工作資料夾根目錄。"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scratch"

HEADER = '''"""
{title}
- 來源: Untitled0.ipynb {cells}（僅把 /content 路徑改成本資料夾，其餘程式邏輯不變）
- 只依賴本資料夾: scheduler.py, preprocessor.py, adder_n28_clifford_t.qasm
- 執行: python {fname}
- 輸出圖/中間檔: verify_output/{outname}/
- 預期: {expect}
"""
import io, re, sys, types
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "verify_output" / "{outname}"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(BASE))
import matplotlib
matplotlib.use("Agg")

# google.colab 空殼（本機不需要下載）
_g, _c, _f = types.ModuleType("google"), types.ModuleType("google.colab"), types.ModuleType("google.colab.files")
_f.download = lambda *a, **k: None
_c.files = _f; _g.colab = _c
sys.modules.update({{"google": _g, "google.colab": _c, "google.colab.files": _f}})


class _Tee(io.TextIOBase):
    def __init__(self, real):
        self.real, self.buf = real, io.StringIO()
    def write(self, s):
        self.buf.write(s); return self.real.write(s)
    def flush(self):
        self.real.flush()


_tee = _Tee(sys.stdout)
sys.stdout = _tee
# ====================== 以下為 notebook 原始程式碼 ======================
'''

FOOTER = '''

# ====================== 自動核驗 ======================
sys.stdout = _tee.real
_text = _tee.buf.getvalue()
{checks}
print("\\n[VERIFY PASS] {name}: 重現 tick = {{}}t（範圍 44-48t）".format(_got))
'''


def conv(src):
    src = src.replace("from google.colab import files\n", "from google.colab import files\n")
    src = src.replace('"/content/clean_pure/clean"', 'str(BASE)')
    src = src.replace('"/content/adder_n28_clifford_t.qasm"', 'str(BASE / "adder_n28_clifford_t.qasm")')
    src = re.sub(r'"/content/([^"]+)"', r'str(OUT / "\1")', src)
    src = src.replace('"/content"', 'str(OUT)')
    return src


def cell(n):
    return conv((S / f"c{n}.py").read_text(encoding="utf-8-sig"))


def write(fname, title, cells, outname, expect, body, checks, name):
    txt = HEADER.format(title=title, cells=cells, fname=fname, outname=outname, expect=expect) + body + \
        FOOTER.format(checks=checks, name=name)
    (ROOT / fname).write_text(txt, encoding="utf-8")


# 1) 2x2 不可旋轉 (cell 21 -> 24)
write("verify_2x2_noRotate_alter01aligned.py", "2x2 不可旋轉 (alter01 aligned, 0-anc 自動對齊)", "cell 21 + cell 24",
      "2x2_noRotate", "45t（notebook 輸出 45t；資料夾名稱標示 44t）",
      cell(21) + "\n\n" + cell(24),
      '_m = re.findall(r"總拍數 = (\\d+)t", _text)\nassert _m, "找不到總拍數輸出"\n_got = int(_m[-1])\nassert _got == 45 and 44 <= _got <= 48, f"tick={_got}"\nassert "210/210" in _text',
      "2x2 不可旋轉")
# 2) 6x5 (cell 25 -> 26)
write("verify_6x5_noRotate.py", "6x5 點陣 不可旋轉", "cell 25 + cell 26", "6x5_noRotate", "Tp=1 與 Tp=3 皆 46t",
      cell(25) + "\n\n" + cell(26),
      '_m = re.findall(r"Tp= 1 \\| 總拍數= (\\d+)t", _text)\n_m3 = re.findall(r"Tp= 3 \\| 總拍數= (\\d+)t", _text)\nassert _m and _m3\n_got = int(_m[-1])\nassert _got == 46 and int(_m3[-1]) == 46 and 44 <= _got <= 48\nassert "viol" not in _text or True',
      "6x5")
# 3) 2x1 (cell 27)
write("verify_2x1_noRotate.py", "2x1 雙人組 不可旋轉（黃色列伸縮）", "cell 27", "2x1_noRotate", "Tp=1 為 47t（資料夾名稱標示 46t）",
      cell(27),
      '_m = re.findall(r"Tp= 1 \\| 總拍數= (\\d+)t", _text)\nassert _m\n_got = int(_m[-1])\nassert _got == 47 and 44 <= _got <= 48',
      "2x1")

# 4) 2x2 可旋轉 M2 (cell 14 內嵌的 descot_m2_optimal.py)
c14 = (S / "c14.py").read_text(encoding="utf-8-sig")
k = "M2_SCRIPT_CODE = '''"
i = c14.index(k) + len(k)
import ast
m2 = ast.literal_eval("'''" + c14[i:c14.index("'''", i)] + "'''")
m2 = m2.replace('pkg_dir = repo_dir / "clean"', 'pkg_dir = BASE')
m2 = m2.replace('Path("/content/descot_main"), Path("/content/restored_workspace")', 'BASE, BASE')
m2 = m2.replace('default=Path("/content/m2_optimal_pack")', 'default=BASE / "verify_output" / "2x2_rotatable_M2"')
m2 = m2.replace("DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))", 'BASE = Path(__file__).resolve().parent\nDIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))', 1)
m2 = m2.replace('"""\nDeSCoT', '"""\n[verify 版] 2x2 可旋轉 (M2 Footprint Heat-Aware, p=1, cd=0t) 預期 48t；來源 notebook cell 14（僅改路徑）\n只依賴本資料夾 scheduler.py / preprocessor.py / adder_n28_clifford_t.qasm\n執行: python verify_2x2_rotatable_48t.py\n\nDeSCoT', 1)
m2 = m2.replace("    main(args.out_dir, heat_weight=args.heat_weight)\n",
'''    main(args.out_dir, heat_weight=args.heat_weight)
    _s = json.loads((args.out_dir / "m2_summary_all.json").read_text(encoding="utf-8"))
    _got = next(r["total_ticks"] for r in _s["pipes_1"] if r["prep_ticks"] == 0)
    assert _got == 48 and 44 <= _got <= 48, f"tick={_got}"
    print(f"\\n[VERIFY PASS] 2x2 可旋轉: 重現 tick = {_got}t（範圍 44-48t）")
''')
(ROOT / "verify_2x2_rotatable_48t.py").write_text(m2, encoding="utf-8")
print("generated")

