@echo off
rem Lanzador de la CLI del estudio para cmd y PowerShell: .\estudio.cmd comando [pieza]
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo No esta instalado el entorno de Python. Ejecuta instalar.cmd en la carpeta del estudio.
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -m estudio %*
exit /b %ERRORLEVEL%
