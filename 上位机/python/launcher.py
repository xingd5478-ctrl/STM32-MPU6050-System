"""Launcher: runs train_all with mems_dl_gpu env and logs to file"""
import subprocess, sys, os

# cd to script directory
os.chdir(os.path.dirname(os.path.abspath(__file__)))

python_exe = r"D:\Anaconda\envs\mems_dl_gpu\python.exe"
if not os.path.exists(python_exe):
    python_exe = sys.executable  # GPU 环境不存在时回退到当前解释器
log_path = os.path.join(os.path.dirname(__file__), "train_output.log")

env = os.environ.copy()
env["PYTHONIOENCODING"] = "utf-8"

with open(log_path, "w", encoding="utf-8") as f:
    proc = subprocess.Popen(
        [python_exe, "-u", "-m", "deep_denoise.train_all"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env,
        text=True, encoding="utf-8", errors="replace",
        bufsize=1
    )
    for line in proc.stdout:
        f.write(line)
        f.flush()
        print(line, end="", flush=True)
    proc.wait()
    f.write(f"\nExit code: {proc.returncode}\n")

print(f"\nDone. Log: {log_path}")
