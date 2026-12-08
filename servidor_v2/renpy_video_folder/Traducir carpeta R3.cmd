@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0"
if errorlevel 1 goto foldererror
echo R3 VIDEO FOLDER - Fix 3
echo Selecciona la carpeta en la ventana del Explorador.
if not exist "launch_folder.py" goto missing
if exist ".venv\Scripts\python.exe" goto existing
py -3.11 -X utf8 -u launch_folder.py
set "RESULT=%ERRORLEVEL%"
goto finish
:existing
".venv\Scripts\python.exe" -X utf8 -u launch_folder.py
set "RESULT=%ERRORLEVEL%"
goto finish
:missing
echo ERROR: Falta launch_folder.py. Descomprime todo el paquete.
set "RESULT=1"
:finish
echo.
echo Codigo de salida: %RESULT%
echo Si hubo un problema, revisa R3-ultimo-inicio.log.
popd
pause
exit /b %RESULT%
:foldererror
echo ERROR: No se pudo abrir la carpeta del programa.
pause
exit /b 1
