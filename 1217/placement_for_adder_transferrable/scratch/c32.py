from pathlib import Path
import shutil
import sys
import zipfile

repro_zip = Path("/content/descot_m2_optimal_repro.zip")
repro_dir = Path("/content/repro_extracted")
shutil.rmtree(repro_dir, ignore_errors=True)
repro_dir.mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(repro_zip, "r") as zf:
    zf.extractall(repro_dir)

found_m2 = list(repro_dir.rglob("descot_m2_optimal.py"))
assert found_m2, f"在 {repro_zip} 內找不到 descot_m2_optimal.py，內容為: {[p.name for p in repro_dir.rglob('*')]}"

shutil.copy2(found_m2[0], Path("/content/descot_m2_optimal.py"))
print(f"已從 {found_m2[0]} 還原原版 /content/descot_m2_optimal.py ({Path('/content/descot_m2_optimal.py').stat().st_size:,} bytes)")
