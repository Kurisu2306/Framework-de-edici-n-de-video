# Comprueba que el estudio está listo: FFmpeg, Python, paquetes, Whisper, GPU y Marca.
# Uso (PowerShell, en la carpeta del estudio):  .\comprobar.ps1
$ErrorActionPreference = "Stop"

$raiz = $PSScriptRoot
$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "No está instalado el entorno de Python del estudio." -ForegroundColor Red
    Write-Host "Ejecuta primero:  Set-ExecutionPolicy -Scope Process Bypass  y después  .\instalar.ps1"
    exit 1
}

Push-Location $raiz
try {
    & $python -m estudio comprobar
    $codigo = $LASTEXITCODE
}
finally {
    Pop-Location
}
exit $codigo
