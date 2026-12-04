@echo off
cd /d "%~dp0"
set "PY=C:\Users\cj\AppData\Local\Programs\Python\Python314\pythonw.exe"
if not exist "%PY%" set "PY=pythonw"
for %%f in (*.py) do start "" "%PY%" "%%f"
