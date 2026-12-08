@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
echo Servidor RenPy Video R3 - Neural Natural
echo Cierra el juego y detiene R1 con Ctrl+C si sigue preparando.
set "GAME="
set /p "GAME=Carpeta principal del juego: "
if not defined GAME goto bad
set "GAME=%GAME:"=%"
for %%I in ("%GAME%") do set "GAME=%%~fI"
if not exist "%GAME%\game\." goto bad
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
echo 1 - Prueba nueva: 3 videos, temporal + LaMa (recomendado)
echo 2 - Prueba nueva: 3 videos, LaMa forzado (mas lento)
echo 3 - Prueba de 3 videos reutilizando R1 si existe
echo 4 - Todos los videos: temporal + LaMa, reutiliza R1 si existe
choice /C 1234 /N /M "Selecciona 1, 2, 3 o 4: "
if errorlevel 4 goto all
if errorlevel 3 goto reuse
if errorlevel 2 goto lama
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3 --backend auto
goto done
:lama
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3 --backend lama
goto done
:reuse
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3 --backend auto --reuse-r1
goto done
:all
".venv\Scripts\python.exe" natural.py "%GAME%\." --all --backend auto --reuse-r1
:done
set "RESULT=%ERRORLEVEL%"
echo Codigo: %RESULT%. Revisa IA Traductora RenPy Video R3\report-r3.json.
echo Si hay clips aceptados, abre el juego. No se usa banda negra en modo R3.
pause
exit /b %RESULT%
:bad
echo Selecciona la carpeta principal del juego con la IA Traductora RenPy instalada.
goto stop
:deps
echo Comprueba Python 3.11, FFmpeg, FFprobe y las dependencias.
:stop
pause
exit /b 1
