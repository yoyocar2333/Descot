import subprocess

cmds = """
rm -rf /content/descot_main
git clone --depth 1 --branch exp/xz-aware-tactical https://github.com/yoyocar2333/Descot.git /content/descot_main
mkdir -p /content/descot_main/exp_extracted
ln -s /content/descot_main/clean /content/descot_main/exp_extracted/clean
pip install -q python-sat[pblib,aiger]
ls -la /content/descot_main/exp_extracted/clean/ablation_runs/
"""
subprocess.run(["bash", "-c", cmds], check=True)
