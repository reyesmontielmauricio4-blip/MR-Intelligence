@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalar MR Intelligence
where py >nul 2>nul || (echo Falta Python 3.12: descargalo de https://www.python.org/downloads/ y vuelve a abrir este archivo. & pause & exit /b 1)
if not exist .venv py -3.12 -m venv .venv || py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
where nvidia-smi >nul 2>nul && (
  echo Tarjeta NVIDIA encontrada: se instala la version con CUDA.
  python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
) || (
  echo Sin tarjeta NVIDIA: funcionara con el procesador, mas lento.
  python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cpu
)
python -m pip install -r requirements.txt || (echo Fallo la instalacion. & pause & exit /b 1)
where nvidia-smi >nul 2>nul && python -m pip install -r requirements-nvidia.txt
python instalar_modelos.py || (echo No se pudo preparar el modelo. & pause & exit /b 1)
python pruebas\unitarias.py
echo.
echo Listo. Abre iniciar.cmd
pause
