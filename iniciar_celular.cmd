@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe app_celular.py) else (py -3 app_celular.py)
pause
