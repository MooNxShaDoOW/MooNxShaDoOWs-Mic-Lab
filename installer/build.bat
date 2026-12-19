@echo off
rem Rebuilds Setup.exe (top of the folder) from installer\Setup.cs with the C# compiler that ships with Windows.
rem Only needed if you change Setup.cs - the released Setup.exe is already built.
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo The Windows C# compiler wasn't found.
  pause
  exit /b 1
)
"%CSC%" /nologo /target:winexe /optimize+ /out:"..\Setup.exe" /win32icon:"..\icon.ico" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "Setup.cs"
if errorlevel 1 (
  echo Build failed - see the message above.
  pause
  exit /b 1
)
echo Built ..\Setup.exe
pause
