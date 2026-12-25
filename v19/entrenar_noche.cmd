@echo off
rem Entrena MR v1.9 toda la noche. Lanzar OCULTO. Si se cae, sigue desde el ultimo guardado (cada 15 min).
rem Uso: entrenar_noche.cmd NOMBRE [k=v ...]
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set FOR_DISABLE_CONSOLE_CTRL_HANDLER=1
set PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
set NOMBRE=%1
set LOG=v19\entreno\%NOMBRE%.log
if not exist v19\entreno mkdir v19\entreno
del v19\entreno\%NOMBRE%_listo.txt 2>nul
set INTENTO=0
:otra
set /a INTENTO+=1
echo INICIO %INTENTO% %DATE% %TIME% >> %LOG%
py -3 -W ignore v19\entrenar_dfine.py %* >> %LOG% 2>&1
if %ERRORLEVEL%==0 goto fin
echo CAIDA %INTENTO% %DATE% %TIME% >> %LOG%
if %INTENTO% GEQ 8 goto fallo
ping -n 31 127.0.0.1 > nul
goto otra
:fallo
echo FALLO > v19\entreno\%NOMBRE%_listo.txt
exit /b 1
:fin
echo FIN 0 %DATE% %TIME% >> %LOG%
echo LISTO > v19\entreno\%NOMBRE%_listo.txt
