@echo off
rem Entrena MR v1.8 completo (se reanuda solo si se cae). Lanzar OCULTO y no usar la tarjeta de video mientras corre.
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set FOR_DISABLE_CONSOLE_CTRL_HANDLER=1
set PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
set INTENTO=0
del v18\v18_listo.txt 2>nul
:otra
set /a INTENTO+=1
echo INICIO %INTENTO% %DATE% %TIME% >> entrenamientos\mr_v18.log
py -3 v18\entrenar.py modelos\nuevos\yolo26l.pt mr_v18 imgsz=800 multi_scale=0.12 %* >> entrenamientos\mr_v18.log 2>&1
if %ERRORLEVEL%==0 goto fin
echo CAIDA %INTENTO% %DATE% %TIME% >> entrenamientos\mr_v18.log
if %INTENTO% GEQ 5 goto fallo
ping -n 21 127.0.0.1 > nul
goto otra
:fallo
echo FALLO > v18\v18_listo.txt
exit /b 1
:fin
echo FIN 0 %DATE% %TIME% >> entrenamientos\mr_v18.log
echo LISTO > v18\v18_listo.txt
