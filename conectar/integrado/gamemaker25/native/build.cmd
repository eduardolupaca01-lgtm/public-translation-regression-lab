@echo off
setlocal
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%i"
if not defined VSROOT exit /b 2
call "%VSROOT%\Common7\Tools\VsDevCmd.bat" -arch=x86 -host_arch=x64
if errorlevel 1 exit /b 3
pushd "%~dp0"
cl /nologo /O2 /MT /c /Iminhook/include minhook/src/buffer.c minhook/src/hook.c minhook/src/trampoline.c minhook/src/hde/hde32.c
if errorlevel 1 exit /b 4
cl /nologo /O2 /MT /EHsc /std:c++17 /LD /Iminhook/include bridge.cpp buffer.obj hook.obj trampoline.obj hde32.obj /link /OUT:"%PGMM_BIN%\pgmm-native.dll"
if errorlevel 1 exit /b 5
cl /nologo /O2 /MT /EHsc /std:c++17 launch.cpp /link /OUT:"%PGMM_BIN%\pgmm-launch.exe"
if errorlevel 1 exit /b 6
cl /nologo /Od /MT /EHsc /std:c++17 fixture.cpp /link /OUT:"%PGMM_BIN%\pgmm-fixture.exe"
if errorlevel 1 exit /b 7
popd
exit /b 0
