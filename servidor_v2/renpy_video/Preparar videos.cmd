@echo off
setlocal
cd /d "%~dp0"
echo Servidor RenPy Video R1 - experimental
echo Cierra el juego antes de continuar.
set /p "GAME=Ruta de la carpeta descomprimida del juego: "
set "GAME=%GAME:"=%"
if not exist "%GAME%\game" goto fail
where ffmpeg >nul 2>&1 || goto fail
where ffprobe >nul 2>&1 || goto fail
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
)
".venv\Scripts\python.exe" prepare.py "%GAME%" --lang en --white --top 0.88 --fps 6
set "RESULT=%ERRORLEVEL%"
echo Codigo de salida: %RESULT%. Revisa report.json en IA Traductora RenPy Video.
pause
exit /b %RESULT%
:fail
echo Revisa Python 3.11, FFmpeg y FFprobe en PATH y la carpeta del juego.
pause
exit /b 1
