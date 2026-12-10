"""PINN 消融实验: 在同一个通道上对比 LSTM vs LSTM-Physics"""
import subprocess, sys, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))
python_exe = r"D:\Anaconda\envs\mems_dl_gpu\python.exe"
log_path = os.path.join(os.path.dirname(__file__), "pinn_ablation.log")
env = os.environ.copy()
env["PYTHONIOENCODING"] = "utf-8"

# Run physics_informed training for gy_dps and pitch_deg
code = """
from deep_denoise.physics_informed import train_physics_informed
import os
csv_path = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', 'matlab', 'experiments', 'experiment1_static_2h.csv'))
save_dir = os.path.join(os.path.dirname(__file__), 'checkpoints_deep')

print('\\n' + '#'*60)
print('# PINN Ablation: LSTM-Physics for gy_dps')
print('#'*60)
r1 = train_physics_informed(csv_path, 'gy_dps', save_dir, lambda_phys=0.1, lambda_bias=0.05)

print('\\n' + '#'*60)
print('# PINN Ablation: LSTM-Physics for pitch_deg')
print('#'*60)
r2 = train_physics_informed(csv_path, 'pitch_deg', save_dir, lambda_phys=0.1, lambda_bias=0.05)

print(f'\\nPINN Results: gy_dps={r1:.6f}  pitch_deg={r2:.6f}')
"""

with open(log_path, "w", encoding="utf-8") as f:
    proc = subprocess.Popen(
        [python_exe, "-u", "-c", code],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, text=True, encoding="utf-8", errors="replace", bufsize=1
    )
    for line in proc.stdout:
        f.write(line)
        f.flush()
    proc.wait()
    f.write(f"\nExit: {proc.returncode}\n")
    print(f"PINN ablation done. Exit: {proc.returncode}")
