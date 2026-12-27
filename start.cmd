@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "APP_PY=python"
if exist "..\..\.venv\Scripts\python.exe" set "APP_PY=..\..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "APP_PY=.venv\Scripts\python.exe"
"%APP_PY%" -B "main.py"
set "APP_RESULT=%errorlevel%"
popd
if not "%APP_RESULT%"=="0" pause
exit /b %APP_RESULT%
