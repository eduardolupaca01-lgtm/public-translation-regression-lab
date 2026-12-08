@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
echo Servidor RenPy Video R3 - Neural Natural CLEAN
echo Usa la segunda copia LIMPIA de Godson. La primera puede seguir trabajando.
set "GAME="
set /p "GAME=Carpeta principal de la nueva copia: "
if not defined GAME goto bad
set "GAME=%GAME:"=%"
for %%I in ("%GAME%") do set "GAME=%%~fI"
if not exist "%GAME%\game\." goto bad
if exist "%GAME%\IA Traductora RenPy Video" goto contaminated
if exist "%GAME%\game\ia_servidor_video_r1" goto contaminated
if not exist "%GAME%\IA Traductora RenPy\owner-v1.json" goto bad
where ffmpeg >nul 2>&1 || goto deps
where ffprobe >nul 2>&1 || goto deps
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 goto deps
)
".venv\Scripts\python.exe" -m pip install -r requirements-r3.txt
if errorlevel 1 goto deps
echo.
echo 1 - Prueba independiente: 3 videos, temporal + LaMa (recomendado)
echo 2 - Prueba independiente: 3 videos, LaMa forzado
echo 3 - Benchmark sintetico: temporal + LaMa
echo 4 - Todos los videos, temporal + LaMa
choice /C 1234 /N /M "Selecciona 1, 2, 3 o 4: "
if errorlevel 4 goto all
if errorlevel 3 goto bench
if errorlevel 2 goto lama
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3 --backend auto
goto done
:lama
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3 --backend lama
goto done
:bench
".venv\Scripts\python.exe" benchmark.py --backend auto --output "%GAME%\benchmark-r3.json"
goto done
:all
".venv\Scripts\python.exe" natural.py "%GAME%\." --all --backend auto
:done
set "RESULT=%ERRORLEVEL%"
echo Codigo: %RESULT%. Revisa IA Traductora RenPy Video R3\report-r3.json o benchmark-r3.json.
echo Si hay clips aceptados, abre esta copia del juego.
pause
exit /b %RESULT%
:contaminated
echo Esta copia contiene R1. NO se ha tocado. Selecciona otra copia limpia.
goto stop
:bad
echo Selecciona la carpeta principal del juego con la IA Traductora RenPy normal instalada.
goto stop
:deps
echo Comprueba Python 3.11, FFmpeg, FFprobe y las dependencias.
:stop
pause
exit /b 1
