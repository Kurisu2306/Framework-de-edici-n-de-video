"""Material sintético para pruebas (solo ffmpeg, sin red)."""
from __future__ import annotations

import random
import struct
import wave
from pathlib import Path

from estudio.ffmpeg import ejecutar
from estudio.rutas import Pieza

TASA = 48000


def _audio_rafagas(ruta_wav: Path, duracion: float, semilla: int, desfase: float):
    """Ráfagas de ruido blanco deterministas por semilla.

    El patrón se genera sobre la línea de tiempo sin desplazar (el consumo del
    RNG no depende de `desfase`); luego se desplaza un número entero de
    muestras: salida[i] = base[i - s], con s = round(desfase * TASA).
    """
    rng = random.Random(semilla)
    s = round(desfase * TASA)
    largo_base = int((duracion + abs(desfase) + 1) * TASA)
    base = [0] * largo_base
    t = 0.3 + rng.random() * 0.3
    while t < largo_base / TASA:
        largo = 0.05 + rng.random() * 0.15
        amp = 12000 + rng.randint(0, 12000)
        ini = int(t * TASA)
        fin = int((t + largo) * TASA)
        for i in range(ini, min(fin, largo_base)):
            base[i] = rng.randint(-amp, amp)
        t += largo + 0.15 + rng.random() * 0.5
    total = int(duracion * TASA)
    muestras = [base[i - s] if 0 <= i - s < largo_base else 0 for i in range(total)]
    with wave.open(str(ruta_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TASA)
        w.writeframes(struct.pack(f"<{total}h", *muestras))


def crear_toma(ruta: Path, ancho: int, alto: int, duracion: float, fps: int = 30,
               patron_audio_semilla: int = 0, desfase: float = 0.0,
               vfr: bool = False) -> Path:
    """Video testsrc2 + audio de ráfagas. El evento aparece `desfase` s más tarde."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wav = ruta.with_suffix(".tmp.wav")
    _audio_rafagas(wav, duracion, patron_audio_semilla, desfase)
    vf = []
    pre = []
    if desfase > 0:
        vf.append(f"tpad=start_duration={desfase}:start_mode=clone")
    elif desfase < 0:
        pre = ["-ss", f"{-desfase}"]
    if vfr:
        vf.append("select='not(eq(mod(n,7),3))'")
    args = [*pre, "-f", "lavfi", "-i",
            f"testsrc2=size={ancho}x{alto}:rate={fps}:duration={duracion + abs(desfase)}",
            "-i", str(wav)]
    if vf:
        args += ["-vf", ",".join(vf)]
    args += ["-t", f"{duracion}", "-c:v", "libx264", "-preset", "ultrafast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000"]
    if vfr:
        args += ["-fps_mode", "vfr"]
    args.append(str(ruta))
    try:
        ejecutar(args)
    finally:
        wav.unlink(missing_ok=True)
    return ruta


def crear_pieza(tmp: Path, camaras=("horizontal", "vertical"), escenas: int = 2,
                tomas: int = 2) -> Pieza:
    raiz = Path(tmp) / "Pieza"
    pieza = Pieza(raiz)
    for c in (pieza.bruto, pieza.locucion, pieza.musica):
        c.mkdir(parents=True, exist_ok=True)
    tams = {"horizontal": (320, 180, "H"), "vertical": (180, 320, "V")}
    # La toma real 1920x1080 solo se usa en pruebas puntuales; aquí, tamaño chico.
    semilla = 0
    for e in range(1, escenas + 1):
        for t in range(1, tomas + 1):
            semilla += 1
            for cam in camaras:
                w, h, suf = tams[cam]
                crear_toma(pieza.bruto / f"E{e:02d}_T{t:02d}_{suf}.mp4", w, h, 3.0,
                           patron_audio_semilla=semilla)
    (raiz / "guion.txt").write_text(
        "\n\n".join(f"ESCENA {e}\nTexto de la escena {e}." for e in range(1, escenas + 1))
        + "\n", encoding="utf-8")
    return pieza


def _buscar_fuente() -> Path:
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
              "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            return Path(p)
    for base in ("/usr/share/fonts", "C:/Windows/Fonts"):
        if Path(base).exists():
            for f in sorted(Path(base).rglob("*.ttf")):
                return f
    raise FileNotFoundError("No se encontró ninguna fuente .ttf en el sistema")


def crear_marca(tmp: Path) -> Path:
    import shutil
    d = Path(tmp) / "Marca"
    (d / "fuentes").mkdir(parents=True, exist_ok=True)
    ejecutar(["-f", "lavfi", "-i", "color=c=red:s=200x100,format=rgba", "-frames:v", "1",
              str(d / "logo.png")])
    for nombre, (w, h) in (("cortinilla_vertical.mp4", (180, 320)),
                           ("cortinilla_horizontal.mp4", (320, 180))):
        ejecutar(["-f", "lavfi", "-i", f"color=c=blue:s={w}x{h}:r=30:d=1",
                  "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1",
                  "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                  "-shortest", str(d / nombre)])
    fuente = _buscar_fuente()
    shutil.copy(fuente, d / "fuentes" / fuente.name)
    return d
