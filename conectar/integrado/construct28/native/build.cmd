@echo off
setlocal
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%i"
if not defined VSROOT exit /b 2
call "%VSROOT%\Common7\Tools\VsDevCmd.bat" -arch=x86 -host_arch=x64
if errorlevel 1 exit /b 3
pushd "%~dp0"
cl /nologo /O2 /MT /EHsc /std:c++17 /LD bridge.cpp /link user32.lib /OUT:"%CC_BIN%\classic-native.dll"
if errorlevel 1 exit /b 4
cl /nologo /O2 /MT /EHsc /std:c++17 launch.cpp /link /OUT:"%CC_BIN%\classic-launch.exe"
if errorlevel 1 exit /b 5
cl /nologo /O2 /MT /EHsc /std:c++17 /DIA_CC_TEST bridge.cpp /link user32.lib /OUT:"%CC_BIN%\classic-fixture.exe"
if errorlevel 1 exit /b 6
"%CC_BIN%\classic-fixture.exe"
if errorlevel 1 exit /b 7
popd
exit /b 0
