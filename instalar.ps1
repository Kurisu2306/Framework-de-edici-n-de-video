# Instalador del estudio de vídeo para Windows 10/11.
# Uso (PowerShell, en la carpeta del estudio):
#   instalar.cmd   (desde cmd o PowerShell, o con doble clic)
# Se puede ejecutar tantas veces como haga falta: solo instala lo que falte.
$ErrorActionPreference = "Stop"

$raiz = $PSScriptRoot
$venv = Join-Path $raiz ".venv"
$python = Join-Path $venv "Scripts\python.exe"
$rutaConfig = Join-Path $raiz "config.json"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

function Paso([string]$texto) {
    Write-Host ""
    Write-Host "==> $texto" -ForegroundColor Cyan
}

function Ok([string]$texto) {
    Write-Host "    $texto" -ForegroundColor Green
}

function Aviso([string]$texto) {
    Write-Host "    $texto" -ForegroundColor Yellow
}

# Ejecuta un programa y para la instalación si falla.
function Ejecutar([string]$programa, [string[]]$argumentos, [string]$queHace) {
    & $programa @argumentos
    if ($LASTEXITCODE -ne 0) {
        throw "Ha fallado: $queHace (código $LASTEXITCODE)."
    }
}

# Devuelve $true si el programa termina bien (sin mostrar nada ni detener el script).
function Funciona([string]$programa, [string[]]$argumentos) {
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $programa @argumentos *> $null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
    finally {
        $ErrorActionPreference = $anterior
    }
}

function Recargar-Path {
    $maquina = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $usuario = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$maquina;$usuario"
}

function Intentar([string]$programa, [string[]]$argumentos) {
    # Como Funciona, pero mostrando la salida (descargas largas con barra de progreso).
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $programa @argumentos
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
    finally {
        $ErrorActionPreference = $anterior
    }
}

# Códigos de winget que no son un error: "ya instalado" y "no hay actualización aplicable".
$WingetYaInstalado = @(-1978335189, -1978335135)

function Instalar-ConWinget([string]$id, [string]$nombre, [string]$comando) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "No se encuentra winget. Instala ""Instalador de aplicación"" desde Microsoft Store e inténtalo de nuevo, o instala $nombre a mano."
    }
    Write-Host "    Instalando $nombre con winget (puede tardar unos minutos)..."
    # --source winget: sin él, winget también consulta Microsoft Store (msstore), que
    # falla en redes con inspección de certificados y hace fallar la instalación.
    & winget install -e --id $id --source winget --accept-source-agreements --accept-package-agreements
    $codigo = $LASTEXITCODE
    if ($codigo -ne 0 -and ($WingetYaInstalado -notcontains $codigo)) {
        throw "Ha fallado: instalar $nombre con winget (código $codigo)."
    }
    Recargar-Path
    if ($comando -and -not (Get-Command $comando -ErrorAction SilentlyContinue)) {
        Aviso "$nombre está instalado pero Windows todavía no lo encuentra ($comando)."
        Aviso "Cierra esta ventana, abre otra en esta carpeta y vuelve a ejecutar instalar.cmd"
    }
}

function Leer-Config {
    $texto = [IO.File]::ReadAllText($rutaConfig, [Text.Encoding]::UTF8)
    return ($texto | ConvertFrom-Json)
}

function Guardar-Config($config) {
    $json = $config | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($rutaConfig, $json, (New-Object System.Text.UTF8Encoding($false)))
    # config.json está en git: que este cambio local no aparezca como modificado ni se suba.
    if ((Get-Command git -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $raiz ".git"))) {
        if (-not (Funciona "git" @("-C", $raiz, "update-index", "--skip-worktree", "config.json"))) {
            Aviso "No se pudo marcar config.json como cambio local en git (no es grave)."
        }
    }
}

Push-Location $raiz
try {
    Write-Host "Instalación del estudio de vídeo" -ForegroundColor Cyan
    Write-Host "Carpeta: $raiz"

    # 1. FFmpeg ---------------------------------------------------------------
    Paso "FFmpeg"
    Recargar-Path
    if ((Get-Command ffmpeg -ErrorAction SilentlyContinue) -and (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
        Ok "FFmpeg ya está instalado."
    }
    else {
        Instalar-ConWinget "Gyan.FFmpeg" "FFmpeg" "ffmpeg"
        if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
            throw "FFmpeg se ha instalado pero no aparece en el PATH. Cierra esta ventana, abre otra en esta carpeta y vuelve a ejecutar instalar.cmd"
        }
        Ok "FFmpeg instalado."
    }

    # 2. Python 3.12 ----------------------------------------------------------
    Paso "Python"
    $usarPy = Funciona "py" @("-3.12", "-c", "import sys")
    $usarPython = $false
    if (-not $usarPy) {
        $usarPython = Funciona "python" @("-c", "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)")
    }
    if (-not ($usarPy -or $usarPython)) {
        Instalar-ConWinget "Python.Python.3.12" "Python 3.12" "py"
        $usarPy = Funciona "py" @("-3.12", "-c", "import sys")
        if (-not $usarPy) {
            $usarPython = Funciona "python" @("-c", "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)")
        }
        if (-not ($usarPy -or $usarPython)) {
            throw "Python se ha instalado pero no se encuentra. Cierra esta ventana, abre otra en esta carpeta y vuelve a ejecutar instalar.cmd"
        }
    }
    Ok "Python disponible."

    # 3. Entorno virtual y paquetes -------------------------------------------
    Paso "Entorno de Python (.venv) y paquetes"
    if (Test-Path $python) {
        Ok "El entorno .venv ya existe."
    }
    else {
        if ($usarPy) {
            Ejecutar "py" @("-3.12", "-m", "venv", $venv) "crear el entorno .venv"
        }
        else {
            Ejecutar "python" @("-m", "venv", $venv) "crear el entorno .venv"
        }
        Ok "Entorno .venv creado."
    }
    Ejecutar $python @("-m", "pip", "install", "-U", "pip") "actualizar pip"
    Ejecutar $python @("-m", "pip", "install", "-e", ".") "instalar los paquetes del estudio"
    Ok "Paquetes instalados."

    # 4. GPU NVIDIA (opcional; si algo falla se sigue con la CPU) ---------------
    Paso "Tarjeta gráfica NVIDIA"
    if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
        Write-Host "    Se ha detectado una GPU NVIDIA: se prueba para transcribir más rápido."
        $gpuOk = $false
        Write-Host "    Instalando las librerías CUDA (más de 1 GB; puede tardar varios minutos)..."
        if (-not (Intentar $python @("-m", "pip", "install", "nvidia-cublas-cu12", "nvidia-cudnn-cu12"))) {
            Aviso "No se pudieron instalar las librerías CUDA; se usará el procesador (CPU)."
        }
        else {
            # Prueba con el modelo small (el de la CPU, se descarga igualmente) antes de bajar medium.
            $prueba = Join-Path $env:TEMP "estudio_prueba_gpu.py"
            $codigoPrueba = @'
import math, os, struct, sys, tempfile, wave
from estudio.analisis import registrar_dlls_nvidia
registrar_dlls_nvidia()
from faster_whisper import WhisperModel
ruta = os.path.join(tempfile.gettempdir(), "estudio_prueba_gpu.wav")
with wave.open(ruta, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000))) for i in range(16000)))
modelo = WhisperModel(sys.argv[1], device="cuda", compute_type="float16")
segmentos, _ = modelo.transcribe(ruta, language="es", vad_filter=False)
list(segmentos)
print("GPU OK")
'@
            [IO.File]::WriteAllText($prueba, $codigoPrueba, (New-Object System.Text.UTF8Encoding($false)))
            Write-Host "    Probando la GPU (descarga el modelo small, unos 0,5 GB)..."
            if (Intentar $python @($prueba, "small")) {
                Write-Host "    La GPU funciona. Descargando el modelo Whisper medium (más preciso, 1,5 GB)..."
                if (Intentar $python @("-c", "from faster_whisper.utils import download_model; download_model('medium')")) {
                    $gpuOk = $true
                }
                else {
                    Aviso "No se pudo descargar el modelo medium; se usará el procesador (CPU)."
                }
            }
            else {
                Aviso "La GPU no ha funcionado con Whisper; se usará el procesador (CPU)."
                Aviso "Actualizar el controlador de NVIDIA y volver a ejecutar instalar.cmd puede solucionarlo."
            }
            Remove-Item $prueba -ErrorAction SilentlyContinue
        }
        if ($gpuOk) {
            $config = Leer-Config
            if ($config.whisper.dispositivo -ne "cuda" -or $config.whisper.modelo -ne "medium") {
                $config.whisper.dispositivo = "cuda"
                $config.whisper.modelo = "medium"
                Guardar-Config $config
            }
            Ok "config.json usa la GPU: dispositivo ""cuda"" y modelo ""medium""."
        }
        else {
            $config = Leer-Config
            if ($config.whisper.dispositivo -eq "cuda") {
                # Una instalación anterior activó la GPU y ya no funciona: volver a la CPU.
                $config.whisper.dispositivo = "cpu"
                $config.whisper.modelo = "small"
                Guardar-Config $config
                Aviso "config.json vuelve a usar el procesador (CPU) con el modelo small."
            }
        }
    }
    else {
        Ok "No hay GPU NVIDIA: se usará el procesador (CPU)."
    }

    # 5. Modelo de Whisper ----------------------------------------------------
    $config = Leer-Config
    $modelo = $config.whisper.modelo
    Paso "Modelo de transcripción Whisper ""$modelo"" (la primera vez descarga varios cientos de MB)"
    Ejecutar $python @("-c", "from faster_whisper.utils import download_model; download_model('$modelo')") "descargar el modelo Whisper $modelo"
    Ok "Modelo listo."

    # 6. Carpeta de proyectos -------------------------------------------------
    Paso "Carpeta de proyectos"
    $proyectos = $config.proyectos
    if (-not [IO.Path]::IsPathRooted($proyectos)) {
        $proyectos = Join-Path $raiz $proyectos
    }
    if (Test-Path $proyectos) {
        Ok "Ya existe: $proyectos"
    }
    else {
        New-Item -ItemType Directory -Path $proyectos | Out-Null
        Ok "Creada: $proyectos"
    }

    # 7. Comprobación final ---------------------------------------------------
    Paso "Comprobación"
    & (Join-Path $raiz "comprobar.ps1")
    if ($LASTEXITCODE -eq 0) {
        Write-Host ""
        Write-Host "Instalación terminada. Abre esta carpeta en VS Code y pide a Claude: edita todo" -ForegroundColor Green
    }
    else {
        Write-Host ""
        Aviso "Instalación terminada, pero falta algo (marcado con una X arriba)."
        Aviso "Si solo faltan archivos de Marca (logo y cortinillas), cópialos en la carpeta Marca y ejecuta .\comprobar.ps1"
    }
}
catch {
    Write-Host ""
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Corrige el problema y vuelve a ejecutar instalar.cmd (es seguro repetirlo)." -ForegroundColor Red
    exit 1
}
finally {
    Pop-Location
}
