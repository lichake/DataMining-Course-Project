@echo off
setlocal
cd /d "%~dp0"
set "TEMP=D:\JobRepro_20261216\tmp"
set "TMP=%TEMP%"
set "PYTHONUTF8=1"
"D:\JobRepro_20261216\env\Scripts\python.exe" reproduce.py %*
exit /b %errorlevel%
