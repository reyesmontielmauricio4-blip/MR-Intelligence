@echo off
cd /d "%~dp0"
if exist .venv\Scripts\pythonw.exe (start "" .venv\Scripts\pythonw.exe mr_intelligence.py) else (start "" pyw -3 mr_intelligence.py)
