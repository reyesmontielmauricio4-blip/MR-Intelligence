@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalar MR Intelligence
rem PyTorch, numpy y scipy solo tienen paquetes para Python 3.12, 3.13 y 3.14 de 64 bits
set "SIRVE=import sys; sys.exit(not ((3,12) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32))"
if exist .venv (.venv\Scripts\python.exe -c "import pip; %SIRVE%" >nul 2>nul || (echo El entorno .venv no sirve o quedo a medias: se rehace. & rmdir /s /q .venv & if exist .venv (echo No se pudo borrar la carpeta .venv. Cierra MR Intelligence y vuelve a abrir este archivo. & pause & exit /b 1)))
set "PY="
if not exist .venv echo Buscando Python...
if not exist .venv for %%v in (3.12 3.13 3.14) do if not defined PY py -%%v -c "%SIRVE%" >nul 2>nul && set "PY=%%v"
if not exist .venv if not defined PY (echo Falta Python 3.12. Baja "Windows installer 64-bit" de https://www.python.org/downloads/release/python-31210/ , instalalo y vuelve a abrir este archivo. & pause & exit /b 1)
if not exist .venv py -%PY% -m venv .venv || (echo No se pudo crear el entorno .venv. Revisa el espacio en disco y vuelve a abrir este archivo. & pause & exit /b 1)
rem Sin activate.bat: guarda la ruta donde se creo, y si la carpeta se movio todo se instalaria en otro Python
set "VIRTUAL_ENV=%~dp0.venv"
set "PATH=%~dp0.venv\Scripts;%PATH%"
python -m pip install --upgrade pip
rem CAP = generacion de la tarjeta por 10. 75 o mas: GTX 16xx, RTX 20xx y nuevas. De 50 a 74, GTX 9xx y 10xx: solo CUDA 12.6 y sin TensorRT
set CAP=0
for /f "tokens=1,2 delims=. " %%a in ('nvidia-smi --query-gpu^=compute_cap --format^=csv^,noheader 2^>nul ^| findstr /r "^[0-9][0-9]*\.[0-9]"') do call :mayor %%a%%b
set VER=cpu
if %CAP% geq 50 set VER=cu126
if %CAP% geq 75 set VER=cu128
if %VER%==cu128 echo Tarjeta NVIDIA encontrada: se instala la version con CUDA.
if %VER%==cu126 echo Tarjeta NVIDIA anterior a la GTX 16xx: se instala la version con CUDA 12.6, sin TensorRT.
if %VER%==cpu echo Sin tarjeta NVIDIA que sirva: funcionara con el procesador, mas lento.
if %VER%==cpu where nvidia-smi >nul 2>nul && echo Si tienes una GTX 900 o mas nueva, actualiza su driver en https://www.nvidia.com/drivers y vuelve a abrir este archivo.
rem La version va completa, con +cu128 o +cpu: sin eso pip da por buena la que ya este, aunque sea la de procesador
python -m pip install torch==2.11.0+%VER% torchvision==0.26.0+%VER% --index-url https://download.pytorch.org/whl/%VER% || (echo No se pudo bajar PyTorch para tu equipo. Revisa internet y el espacio en disco, y vuelve a abrir este archivo. & pause & exit /b 1)
python -c "import torch" || (echo PyTorch no abre. Casi siempre falta Microsoft Visual C++: instalalo de https://aka.ms/vs/17/release/vc_redist.x64.exe y vuelve a abrir este archivo. & pause & exit /b 1)
python -m pip install -r requirements.txt || (echo Fallo la instalacion. Revisa internet y el espacio en disco, y vuelve a abrir este archivo. & pause & exit /b 1)
if %VER%==cu128 python -m pip install -r requirements-nvidia.txt
python instalar_modelos.py || (echo No se pudo preparar el modelo. & pause & exit /b 1)
python pruebas\unitarias.py
echo.
echo Listo. Abre iniciar.cmd
pause
exit /b 0

:mayor
if %1 gtr %CAP% set CAP=%1
exit /b 0
