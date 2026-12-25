@echo off
cd /d "%~dp0"
set "P=py -3"
set "W=pyw -3"
if exist .venv\Scripts\pythonw.exe set "P=.venv\Scripts\python.exe"
if exist .venv\Scripts\pythonw.exe set "W=.venv\Scripts\pythonw.exe"
rem pythonw no muestra errores: si falta instalar, se avisa aqui
%P% -c "import sys, importlib.util as u; sys.exit(not u.find_spec('PySide6'))" 2>nul || (echo Falta instalar o la instalacion quedo a medias. Abre instalar.cmd y espera a que diga Listo. & pause & exit /b 1)
start "" %W% mr_intelligence.py
