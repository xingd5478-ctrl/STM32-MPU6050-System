@echo off
chcp 65001 >nul
cd /d "C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\上位机\python"
set PYTHONIOENCODING=utf-8
"D:\Anaconda\envs\mems_dl_gpu\python.exe" -u -m deep_denoise.train_all > train_output.log 2>&1
echo DONE >> train_output.log
