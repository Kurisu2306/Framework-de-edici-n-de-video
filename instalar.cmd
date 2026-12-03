@echo off
rem Instalador del estudio. Funciona desde cmd, PowerShell o con doble clic.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
set CODIGO=%ERRORLEVEL%
rem Con doble clic la ventana se cerraria sola: esperar para poder leer el resultado.
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause
exit /b %CODIGO%
