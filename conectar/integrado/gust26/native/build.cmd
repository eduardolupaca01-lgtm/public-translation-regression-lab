@echo off
setlocal
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%i"
if not defined VSROOT exit /b 2
call "%VSROOT%\Common7\Tools\VsDevCmd.bat" -arch=x64 -host_arch=x64
if errorlevel 1 exit /b 3
pushd "%~dp0"
set "MH=..\..\gamemaker25\native\minhook"
cl /nologo /O2 /MT /c /I"%MH%\include" "%MH%\src\buffer.c" "%MH%\src\hook.c" "%MH%\src\trampoline.c" "%MH%\src\hde\hde64.c"
if errorlevel 1 exit /b 4
cl /nologo /O2 /MT /EHsc /std:c++17 /LD /I"%MH%\include" bridge.cpp buffer.obj hook.obj trampoline.obj hde64.obj /link /OUT:"%GUST_BIN%\gust-native.dll"
if errorlevel 1 exit /b 5
cl /nologo /O2 /MT /EHsc /std:c++17 launch.cpp /link /OUT:"%GUST_BIN%\gust-launch.exe"
if errorlevel 1 exit /b 6
cl /nologo /Od /MT /EHsc /std:c++17 fixture.cpp /link /OUT:"%GUST_BIN%\gust-fixture.exe"
if errorlevel 1 exit /b 7
popd
exit /b 0
