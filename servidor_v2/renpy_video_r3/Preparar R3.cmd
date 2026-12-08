@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
echo Servidor RenPy Video R3 - Natural Temporal (piloto)
echo Cierra el juego y termina el procesamiento R1 antes de continuar.
set "GAME="
set /p "GAME=Carpeta principal del juego: "
if not defined GAME goto bad
set "GAME=%GAME:"=%"
for %%I in ("%GAME%") do set "GAME=%%~fI"
if not exist "%GAME%\game\." goto bad
if not exist "%GAME%\IA Traductora RenPy Video\subtitles.json" goto bad
where ffmpeg >nul 2>&1 || goto deps
where ffprobe >nul 2>&1 || goto deps
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 goto deps
)
".venv\Scripts\python.exe" -m pip install -r requirements-r3.txt
if errorlevel 1 goto deps
echo Se prepararan 3 videos de dialogos primero, reutilizando R1.
".venv\Scripts\python.exe" natural.py "%GAME%\." --limit 3
set "RESULT=%ERRORLEVEL%"
echo Codigo: %RESULT%. Revisa IA Traductora RenPy Video R3\report-r3.json.
echo Si hay clips aceptados, abre el juego. No se usa banda negra en modo R3.
pause
exit /b %RESULT%
:bad
echo No se encontro game o el catalogo R1. Selecciona la carpeta principal.
goto stop
:deps
echo Comprueba Python 3.11, FFmpeg, FFprobe y la instalacion de dependencias.
:stop
pause
exit /b 1
