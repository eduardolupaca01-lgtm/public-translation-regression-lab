@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
echo Servidor RenPy Video R1 - diagnostico de instalacion
echo Cierra el juego antes de continuar.
if not exist "prepare.py" goto missing_files
if not exist "requirements.txt" goto missing_files
if not exist "projection.py" goto missing_files
set "GAME="
set /p "GAME=Ruta de la carpeta del juego, EXE o archive.rpa: "
if not defined GAME goto bad_path
set "GAME=%GAME:"=%"
for %%I in ("%GAME%") do set "GAME=%%~fI"
if exist "%GAME%\game\." goto root_ok
if not exist "%GAME%" goto bad_path
for %%I in ("%GAME%") do set "EXT=%%~xI"
if /i "%EXT%"==".rpa" goto from_rpa
if /i "%EXT%"==".exe" goto from_exe
goto bad_path
:from_rpa
for %%I in ("%GAME%") do set "GAME=%%~dpI"
for %%I in ("%GAME%..") do set "GAME=%%~fI"
goto verify_root
:from_exe
for %%I in ("%GAME%") do set "GAME=%%~dpI"
:verify_root
if not exist "%GAME%\game\." goto bad_path
:root_ok
echo [OK] Carpeta del juego encontrada.
if not exist "%GAME%\IA Traductora RenPy\owner-v1.json" goto missing_translator
echo [OK] Instalacion RenPy detectada.
set "MISSING=0"
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [ERROR] FFmpeg no esta disponible en PATH.
  echo         Ejecuta: winget install --id Gyan.FFmpeg --exact
  set "MISSING=1"
) else (
  echo [OK] FFmpeg encontrado.
)
where ffprobe >nul 2>&1
if errorlevel 1 (
  echo [ERROR] FFprobe no esta disponible en PATH.
  echo         FFprobe viene incluido en el paquete Gyan.FFmpeg.
  set "MISSING=1"
) else (
  echo [OK] FFprobe encontrado.
)
if exist ".venv\Scripts\python.exe" goto check_venv
py -3.11 --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3.11 no esta disponible mediante py.
  echo         Ejecuta: winget install --id Python.Python.3.11 --exact
  set "MISSING=1"
) else (
  echo [OK] Python 3.11 encontrado.
)
if "%MISSING%"=="1" goto missing_dependencies
py -3.11 -m venv .venv
if errorlevel 1 goto venv_error
:check_venv
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else 1)"
if errorlevel 1 goto venv_error
echo [OK] Entorno Python 3.11 disponible.
if "%MISSING%"=="1" goto missing_dependencies
echo Instalando o verificando las dependencias del modulo...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto pip_error
echo Iniciando preparacion de videos...
".venv\Scripts\python.exe" prepare.py "%GAME%\." --lang en --white --top 0.88 --fps 6
set "RESULT=%ERRORLEVEL%"
echo Codigo de salida: %RESULT%. Revisa report.json en IA Traductora RenPy Video si fue generado.
pause
exit /b %RESULT%
:bad_path
echo [ERROR] No se encontro la carpeta game. Selecciona la carpeta donde esta el EXE.
goto stop
:missing_files
echo [ERROR] Coloca este CMD junto a prepare.py, requirements.txt y projection.py.
goto stop
:missing_translator
echo [ERROR] No se encontro IA Traductora RenPy\owner-v1.json. Instala primero la IA Traductora en el juego seleccionado.
goto stop
:missing_dependencies
echo Instala solo los componentes marcados como ERROR y abre de nuevo el lanzador.
goto stop
:venv_error
echo [ERROR] No se pudo crear o abrir el entorno Python 3.11 del modulo.
goto stop
:pip_error
echo [ERROR] Fallo la instalacion de dependencias Python. Revisa los detalles anteriores.
:stop
pause
exit /b 1
