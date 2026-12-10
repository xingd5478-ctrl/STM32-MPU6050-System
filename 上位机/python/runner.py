"""Launcher: runs any deep_denoise module with mems_dl_gpu env and logs to file"""
import subprocess, sys, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

python_exe = r"D:\Anaconda\envs\mems_dl_gpu\python.exe"
module = sys.argv[1] if len(sys.argv) > 1 else "deep_denoise.evaluate"
log_name = sys.argv[2] if len(sys.argv) > 2 else "run.log"
extra_args = sys.argv[3:]

log_path = os.path.join(os.path.dirname(__file__), log_name)
env = os.environ.copy()
env["PYTHONIOENCODING"] = "utf-8"

cmd = [python_exe, "-u", "-m", module] + extra_args
print(f"Running: {' '.join(cmd)}")
print(f"Log: {log_path}")

with open(log_path, "w", encoding="utf-8") as f:
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, text=True, encoding="utf-8", errors="replace", bufsize=1
    )
    for line in proc.stdout:
        f.write(line)
        f.flush()
    proc.wait()
    f.write(f"\nExit: {proc.returncode}\n")

print(f"Done. Exit: {proc.returncode}")
