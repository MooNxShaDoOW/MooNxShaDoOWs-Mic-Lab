@echo off
rem MooNxShaDoOW's Mic Lab - Setup
rem Builds the installer (installer\Setup.cs) on this PC with the C# compiler that comes with Windows, then opens it.
rem A program built on your own PC isn't treated as an unknown download, and it always matches your Windows.
title MooNxShaDoOW's Mic Lab - Setup
cd /d "%~dp0"
if not exist "installer\Setup.cs" goto :nofiles
if not exist "miclab\app.py" goto :nofiles
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" goto :nocsc
echo Preparing Setup...
if exist "Setup.exe" del /f /q "Setup.exe" >nul 2>&1
"%CSC%" /nologo /target:winexe /optimize+ /out:"Setup.exe" /win32icon:"icon.ico" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "installer\Setup.cs" > "installer\build_log.txt" 2>&1
if errorlevel 1 goto :failed
if not exist "Setup.exe" goto :failed
start "" "Setup.exe"
exit /b 0

:nofiles
echo.
echo  The Mic Lab's files aren't next to Setup.bat.
echo  Right-click the zip, choose Extract All, and run Setup.bat from the extracted folder.
echo.
pause
exit /b 1

:nocsc
echo.
echo  The C# compiler that comes with Windows (.NET Framework 4) wasn't found.
echo  Install ".NET Framework 4.8" from Microsoft, then run Setup.bat again.
echo.
pause
exit /b 1

:failed
echo.
echo  Setup couldn't be prepared. Details are in installer\build_log.txt
echo  (if Setup.exe was removed right away, your antivirus took it - see GUIDE.md, Troubleshooting).
echo.
type "installer\build_log.txt"
echo.
pause
exit /b 1
