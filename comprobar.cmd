@echo off
rem Comprobación del estudio. Funciona desde cmd, PowerShell o con doble clic.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0comprobar.ps1"
set CODIGO=%ERRORLEVEL%
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause
exit /b %CODIGO%
