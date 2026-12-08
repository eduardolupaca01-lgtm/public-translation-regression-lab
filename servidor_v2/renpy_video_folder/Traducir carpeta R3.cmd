@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
echo R3 VIDEO FOLDER - Exportador de videos en espanol
echo Selecciona la carpeta que contiene los videos, no un archivo RPA.
set "VIDEOS="
set /p "Carpeta de videos: "
if not defined VIDEOS goto fail
set "VIDEOS=%VIDEOS:"=%"
for %%I in ("%VIDEOS%") do set "VIDEOS=%%~fI"
if not exist "%VIDEOS%\." goto fail
where ffmpeg >nul 2>&1 || goto fail
where ffprobe >nul 2>&1 || goto fail
if not exist ".venv\Scripts\python.exe" (
 py -3.11 -m venv .venv
 if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements-folder.txt
if errorlevel 1 goto fail
echo.
echo 1 - Traducir SOLO 1 video (prueba rapida)
echo 2 - Escanear todos los videos y contar los que tienen texto
echo 3 - Traducir toda la carpeta y subcarpetas
echo 4 - Traducir SOLO 1 video con LaMa opcional (mas lento)
choice /C 1234 /N /M "Elige 1, 2, 3 o 4: "
if errorlevel 4 goto neural
if errorlevel 3 goto all
if errorlevel 2 goto scan
".venv\Scripts\python.exe" folder_video.py "%VIDEOS%\." --limit 1
goto done
:scan
".venv\Scripts\python.exe" folder_video.py "%VIDEOS%\." --scan-only
goto done
:all
".venv\Scripts\python.exe" folder_video.py "%VIDEOS%\."
goto done
:neural
".venv\Scripts\python.exe" folder_video.py "%VIDEOS%\." --limit 1 --backend neural
:done
echo Consulta la carpeta hermana con sufijo _R3_ES.
pause
exit /b
:fail
echo Comprueba la carpeta, Python 3.11, FFmpeg y FFprobe.
pause
exit /b 1
