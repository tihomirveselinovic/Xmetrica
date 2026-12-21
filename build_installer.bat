@echo off
rem Builds the Windows installer of Xmetrica (Xmetrica-x.y.z-setup.exe).
rem Needs internet; the first build takes 10-20 minutes.
cd /d "%~dp0"
echo.
echo  Xmetrica - building the Windows installer
echo  -----------------------------------------
echo  This downloads Python and R, builds the program, tests it
echo  and makes the installer. The result will be in the "dist" folder.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\build.ps1"
if errorlevel 1 (
  echo.
  echo  *** The build failed. Please send the message above this line. ***
) else (
  start "" "%~dp0dist"
)
echo.
pause
