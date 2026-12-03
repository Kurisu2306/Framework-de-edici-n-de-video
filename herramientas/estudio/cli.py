"""Interfaz de línea de comandos: python -m estudio <comando> [pieza].

La salida es texto breve en español pensado para que Claude la lea y sepa qué
archivo JSON abrir a continuación.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import analisis, ffmpeg, montaje as mt, normalizar, render, revision
from .config import Config, Marca, cargar_config, cargar_marca
from .exportar import exportar
from .guion import procesar_guion
from .inventario import MARCA_APROBADO, Inventario, crear_inventario, estado_pieza
from .rutas import Pieza, RutaProtegida, buscar_guion, ruta_escribible
from .sincronizar import sincronizar

MAX_ITERACIONES = 3
PAQUETES = ("faster_whisper", "scenedetect", "opentimelineio", "docx", "pypdf", "scipy")
RE_ENTREGABLES = re.compile(r"(?im)^\s*entregables\s*:\s*(.+)$")

PLANTILLA_GUION = """\
ESCENA 1 – Presentación
Escribe aquí lo que se dice en la escena 1.

ESCENA 2 – Producto
Escribe aquí lo que se dice en la escena 2.

# Nombra los archivos de bruto/ con escena y toma, y la cámara:
#   E01_T01_H.mp4  -> escena 1, toma 1, cámara horizontal
#   E01_T01_V.mp4  -> escena 1, toma 1, cámara vertical
"""

PLANTILLA_NOTAS = """\
# Notas de la pieza (cliente, tono, música, indicaciones…)
#
# Para cambiar los entregables de esta pieza quita el # de la línea siguiente.
# Formatos: 9x16, 4x5, 16x9 | versiones: completa, 30s, 15s…
# entregables: 9x16, 4x5, 16x9 | completa, 30s
"""


class ErrorCLI(Exception):
    """Error que se muestra al usuario tal cual y termina con código 1."""


# ---------------------------------------------------------------- utilidades

def _utf8() -> None:
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def raiz_repo() -> Path:
    if os.environ.get("ESTUDIO_RAIZ"):
        return Path(os.environ["ESTUDIO_RAIZ"])
    actual = Path.cwd().resolve()
    for d in (actual, *actual.parents):
        if (d / "config.json").is_file() or (
                (d / "pyproject.toml").is_file() and (d / "herramientas" / "estudio").is_dir()):
            return d
    return Path(__file__).resolve().parents[2]


def _resolver_pieza(nombre: str, cfg: Config) -> Pieza:
    ruta = Path(nombre)
    if ruta.is_dir():
        return Pieza(ruta)
    candidata = cfg.proyectos / nombre
    if candidata.is_dir():
        return Pieza(candidata)
    raise ErrorCLI(f"No existe la pieza «{nombre}» (ni como ruta ni en {cfg.proyectos}).")


class TranscriptorFalso:
    """Devuelve siempre las mismas palabras (solo para pruebas)."""

    def __init__(self, ruta: Path):
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.palabras = [analisis.Palabra(str(p["texto"]), float(p["inicio"]),
                                          float(p["fin"]), float(p.get("prob", 1.0)))
                         for p in datos]

    def transcribir(self, audio: Path) -> list[analisis.Palabra]:
        return list(self.palabras)


def _transcriptor(args, cfg: Config):
    if args.transcriptor_falso:
        return TranscriptorFalso(args.transcriptor_falso)
    return analisis.TranscriptorWhisper(cfg.whisper_modelo, cfg.whisper_dispositivo)


def leer_entregables(pieza: Pieza) -> tuple[list[str] | None, list[str] | None]:
    """Formatos y versiones de la línea `entregables:` de notas.txt (None = por defecto)."""
    if not pieza.notas.is_file():
        return None, None
    m = RE_ENTREGABLES.search(pieza.notas.read_text(encoding="utf-8-sig"))
    if not m:
        return None, None
    izq, _, der = m.group(1).partition("|")
    lista = lambda s: [x.strip() for x in s.split(",") if x.strip()]  # noqa: E731
    formatos, versiones = lista(izq) or None, lista(der) or None
    for f in formatos or []:
        if f not in render.FORMATOS:
            raise ValueError(f"notas.txt: formato desconocido «{f}» "
                             f"(usa {', '.join(render.FORMATOS)}).")
    for v in versiones or []:
        if mt.limite_version(v) is None:
            raise ValueError(f"notas.txt: versión desconocida «{v}» "
                             f"(usa completa, 30s, 15s…).")
    return formatos, versiones


def aviso_versiones(pieza: Pieza, cfg: Config, montaje: mt.Montaje) -> str | None:
    """Aviso si las versiones del montaje no son las pedidas (notas.txt manda sobre
    config.json). No es un error: el montaje puede tener sus motivos."""
    _, versiones = leer_entregables(pieza)
    origen = "notas.txt" if versiones else "config.json"
    pedidas = versiones or cfg.versiones
    faltan = [v for v in pedidas if v not in montaje.versiones]
    sobran = [v for v in montaje.versiones if v not in pedidas]
    if not faltan and not sobran:
        return None
    partes = []
    if faltan:
        partes.append(f"faltan {', '.join(faltan)}")
    if sobran:
        partes.append(f"sobran {', '.join(sobran)}")
    return (f"{origen} pide las versiones {', '.join(pedidas)} y montaje.json tiene "
            f"{', '.join(montaje.versiones)} ({'; '.join(partes)}).")


def duracion_cortinilla(marca: Marca) -> float:
    existentes = [p for p in marca.cortinillas.values() if p and Path(p).is_file()]
    if not existentes:
        raise ErrorCLI("Faltan las cortinillas de la marca: Marca/cortinilla_vertical.mp4 "
                       "y Marca/cortinilla_horizontal.mp4.")
    return max(float(ffmpeg.sondear(p)["format"]["duration"]) for p in existentes)


def _cargar_inventario(pieza: Pieza) -> Inventario:
    ruta = pieza.trabajo / "inventario.json"
    if not ruta.is_file():
        raise ErrorCLI(f"No existe {ruta}. Ejecuta primero «preparar».")
    return Inventario.cargar(ruta)


def _montaje_valido(pieza: Pieza, marca: Marca) -> tuple[Inventario, mt.Montaje, float] | None:
    """Valida, ajusta a palabras y guarda montaje.json. None (con errores impresos) si no vale."""
    inv = _cargar_inventario(pieza)
    montaje = mt.cargar_montaje(pieza)
    an = analisis.cargar_analisis(pieza)
    cort = duracion_cortinilla(marca)
    errores = mt.validar(pieza, montaje, inv, an, cort)
    if not errores:
        ajustado = mt.ajustar_a_palabras(montaje, an)
        if mt.montaje_a_dict(ajustado) != mt.montaje_a_dict(montaje):
            # Solo se reescribe si cambia: así no se invalidan subtítulos editados a mano.
            mt.guardar_montaje(pieza, ajustado)
            montaje = ajustado
            errores = mt.validar(pieza, montaje, inv, an, cort)
    if errores:
        print(f"Montaje con {len(errores)} error(es) ({mt.ruta_montaje(pieza)}):")
        for e in errores:
            print(f"- {e}")
        return None
    return inv, montaje, cort


# ---------------------------------------------------------------- comandos

def cmd_comprobar(args, raiz: Path, cfg: Config, marca: Marca) -> int:
    criticos = 0

    def linea(ok: bool, texto: str, critico: bool = True) -> None:
        nonlocal criticos
        aviso = " (no crítico)" if not ok and not critico else ""
        print(f"{'✔' if ok else '✘'} {texto}{aviso}")
        if not ok and critico:
            criticos += 1

    tiene_ffmpeg = shutil.which("ffmpeg") is not None
    linea(tiene_ffmpeg, "ffmpeg" if tiene_ffmpeg else "ffmpeg: no está en el PATH")
    linea(shutil.which("ffprobe") is not None, "ffprobe")
    libass = False
    if tiene_ffmpeg:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        libass = " ass " in r.stdout
    linea(libass, "ffmpeg con libass (subtítulos)" if libass
          else "ffmpeg sin libass: instala una compilación completa de FFmpeg")
    zscale = tiene_ffmpeg and normalizar.tiene_zscale()
    linea(zscale, "ffmpeg con zscale (vídeo HDR de móvil a SDR)" if zscale
          else "ffmpeg sin zscale: los vídeos HDR de móvil pueden verse lavados",
          critico=False)
    for paquete in PAQUETES:
        try:
            importlib.import_module(paquete)
            linea(True, f"paquete Python {paquete}")
        except ImportError:
            linea(False, f"paquete Python {paquete}: falta (pip install -e .)")
    try:
        from faster_whisper.utils import download_model
        download_model(cfg.whisper_modelo, local_files_only=True)
        linea(True, f"modelo Whisper «{cfg.whisper_modelo}» descargado", critico=False)
    except Exception:
        linea(False, f"modelo Whisper «{cfg.whisper_modelo}»: modelo no descargado "
                     f"(se descargará al primer «preparar»)", critico=False)
    gpu = shutil.which("nvidia-smi") is not None
    linea(gpu, "GPU NVIDIA" if gpu else "GPU NVIDIA: no detectada (se usará CPU)",
          critico=False)
    dir_marca = raiz / "Marca"
    linea(marca.logo is not None, "Marca: logo" if marca.logo
          else f"Marca: falta el logo ({dir_marca / 'logo.png'})")
    for orient in ("vertical", "horizontal"):
        ok = orient in marca.cortinillas
        linea(ok, f"Marca: cortinilla {orient}" if ok else
              f"Marca: falta la cortinilla {orient} ({dir_marca / f'cortinilla_{orient}.mp4'})")
    linea(marca.fuente is not None, "Marca: fuente" if marca.fuente else
          f"Marca: sin fuente en {dir_marca / 'fuentes'} (se usará {marca.fuente_nombre})",
          critico=False)
    ok = cfg.proyectos.is_dir()
    linea(ok, f"Carpeta de proyectos: {cfg.proyectos}" if ok
          else f"Carpeta de proyectos: no existe {cfg.proyectos}", critico=False)
    print("Todo listo." if not criticos else f"Faltan {criticos} elemento(s) crítico(s).")
    return 1 if criticos else 0


def cmd_estado(args, raiz, cfg: Config, marca) -> int:
    if not cfg.proyectos.is_dir():
        print(f"No existe la carpeta de proyectos {cfg.proyectos}.")
        return 0
    piezas = sorted(d for d in cfg.proyectos.iterdir()
                    if d.is_dir() and not d.name.startswith((".", "_")))
    if not piezas:
        print(f"No hay piezas en {cfg.proyectos}.")
    for d in piezas:
        print(f"{d.name}: {estado_pieza(Pieza(d))}")
    return 0


def cmd_nueva_pieza(args, raiz, cfg: Config, marca) -> int:
    nombre = args.nombre.strip()
    if (not nombre or nombre in (".", "..") or ".." in nombre
            or any(c in nombre for c in '<>:"/\\|?*') or nombre.endswith((".", " "))):
        print(f"Nombre de pieza no válido: «{args.nombre}». No uses separadores de ruta, "
              f"«..» ni los caracteres < > : \" / \\ | ? *.")
        return 1
    destino = cfg.proyectos / nombre
    if destino.exists():
        print(f"La pieza ya existe: {destino}")
        return 1
    pieza = Pieza(destino)
    for d in (pieza.bruto, pieza.locucion, pieza.musica):
        d.mkdir(parents=True)
    (destino / "guion.txt").write_text(PLANTILLA_GUION, encoding="utf-8")
    pieza.notas.write_text(PLANTILLA_NOTAS, encoding="utf-8")
    print(f"Pieza creada: {destino}")
    print("Copia el material en bruto/ (y locucion/, musica/) y escribe guion.txt.")
    return 0


def cmd_preparar(args, raiz, cfg: Config, marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    estado = estado_pieza(pieza)
    if estado == "sin_material":
        raise ErrorCLI(f"No hay vídeos en {pieza.bruto}.")
    if estado == "sin_guion":
        _, aviso_guion = buscar_guion(pieza.raiz)
        raise ErrorCLI(aviso_guion or f"No hay guion en {pieza.raiz} (un archivo que empiece "
                       f"por «guion»: guion.txt, .md, .docx o .pdf).")
    espacio = normalizar.aviso_espacio(pieza)
    if espacio:
        print(f"Aviso: {espacio}", flush=True)
    _, aviso_guion = buscar_guion(pieza.raiz)
    if aviso_guion:
        print(f"Aviso: {aviso_guion}", flush=True)
    inv = crear_inventario(pieza, cfg)
    inv = sincronizar(normalizar.normalizar(pieza, inv))
    ruta_inv = ruta_escribible(pieza, pieza.trabajo / "inventario.json")
    inv.guardar(ruta_inv)
    escenas = procesar_guion(pieza)
    analisis.analizar_pieza(pieza, inv, _transcriptor(args, cfg))

    print(f"Pieza {pieza.raiz.name}: {len(inv.clips)} clip(s), "
          f"{len(escenas)} escena(s) en el guion, {normalizar.fps_salida(inv)} fps de salida.")
    por_escena: dict[str, list] = {}
    for c in inv.clips:
        por_escena.setdefault(c.escena, []).append(c)
    for esc in sorted(por_escena, key=int):
        partes = []
        for c in por_escena[esc]:
            camaras = "+".join(sorted(c.camaras))
            desf = [f"{o} {d:+.2f} s" for o, d in c.desfases.items()
                    if o != c.referencia and abs(d) > 1e-3]
            partes.append(f"{c.id} ({camaras}{'; desfase ' + ', '.join(desf) if desf else ''})")
        print(f"  Escena {esc}: {', '.join(partes)}")
    print(f"Locuciones: {', '.join(p.name for p in inv.locuciones) or 'ninguna'}")
    if inv.musica:
        print(f"Música: {', '.join(p.name for p in inv.musica)}")
    for a in inv.avisos:
        print(f"Aviso: {a}")
    print("Lee:")
    print(f"  {ruta_inv}")
    print(f"  {pieza.trabajo / 'guion.json'}")
    print(f"  {pieza.trabajo / 'analisis'}  (un JSON por clip: palabras, silencios, planos)")
    print(f"  {pieza.trabajo / 'fotogramas'}")
    print(f"Después escribe {mt.ruta_montaje(pieza)} y ejecuta «validar».")
    return 0


def cmd_validar(args, raiz, cfg: Config, marca: Marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    res = _montaje_valido(pieza, marca)
    if res is None:
        return 1
    _, montaje, cort = res
    print("Montaje válido")
    aviso = aviso_versiones(pieza, cfg, montaje)
    if aviso:
        print(f"Aviso: {aviso}")
    for nombre, v in montaje.versiones.items():
        total = mt.duracion(v) + cort
        print(f"  {nombre}: {total:.2f} s con cortinilla (límite {mt.limite_version(nombre):g} s)")
    print(f"Montaje: {mt.ruta_montaje(pieza)}")
    return 0


def cmd_render(args, raiz, cfg: Config, marca: Marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    formatos, versiones = leer_entregables(pieza)
    res = _montaje_valido(pieza, marca)
    if res is None:
        return 1
    inv, montaje, _ = res
    aviso = aviso_versiones(pieza, cfg, montaje)
    if aviso:
        print(f"Aviso: {aviso}")
    # Un render nuevo deja sin valor la revisión anterior (y la aprobación).
    revision_previa = pieza.trabajo / "revision.json"
    if revision_previa.exists():
        ruta_escribible(pieza, revision_previa).unlink()
    escritos = render.render_todo(pieza, inv, montaje, cfg, marca, pieza.entregables,
                                  formatos=formatos or cfg.formatos)
    escritos += exportar(pieza, inv, montaje, normalizar.fps_salida(inv))
    print(f"Render terminado: {len(escritos)} archivo(s) en {pieza.entregables}")
    for p in escritos:
        print(f"  {Path(p).name}")
    print("Siguiente paso: «revisar».")
    return 0


def _entregables_revisables(pieza: Pieza, montaje: mt.Montaje) -> list[Path]:
    """Los mismos <version>_<formato>.mp4 que revisa revision.revisar_todo."""
    if not pieza.entregables.is_dir():
        return []
    out = []
    for mp4 in sorted(pieza.entregables.glob("*.mp4")):
        nombre, _, formato = mp4.stem.rpartition("_")
        if nombre in montaje.versiones and formato in render.FORMATOS:
            out.append(mp4)
    return out


def cmd_revisar(args, raiz, cfg: Config, marca: Marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    ruta_guion = pieza.trabajo / "guion.json"
    if not ruta_guion.is_file():
        raise ErrorCLI(f"No existe {ruta_guion}. Ejecuta primero «preparar».")
    datos = json.loads(ruta_guion.read_text(encoding="utf-8"))
    texto_guion = "\n".join(e.get("texto", "") for e in datos.get("escenas", []))
    montaje = mt.cargar_montaje(pieza)
    if not _entregables_revisables(pieza, montaje):
        # No se gasta una iteración si no hay nada renderizado.
        print(f"No hay entregables que revisar en {pieza.entregables}. Ejecuta «render».")
        return 2
    informe = revision.revisar_todo(pieza, montaje, _transcriptor(args, cfg), texto_guion,
                                    duracion_cortinilla(marca), fuente=marca.fuente)
    n = revision.contar_iteracion(pieza)
    print(f"Iteración {n} de {MAX_ITERACIONES}")
    for nombre, r in informe["entregables"].items():
        if r["ok"]:
            print(f"✔ {nombre}: OK")
        else:
            print(f"✘ {nombre}:")
            for p in r["problemas"]:
                print(f"    - {p}")
    print("Hojas de contacto a mirar (ábrelas con Read; cada miniatura lleva su segundo):")
    for nombre, r in informe["entregables"].items():
        for hoja in r["hojas"]:
            print(f"  {hoja}")
    print(f"Informe: {pieza.trabajo / 'revision.json'}")
    if informe["ok"]:
        print("Todo correcto. Mira las hojas de contacto y, si están bien, «cerrar --ok».")
        return 0
    if n >= MAX_ITERACIONES:
        print("Se alcanzó el máximo de iteraciones: ejecuta «cerrar --revisar».")
    else:
        print("Corrige montaje.json, vuelve a «validar», «render» y «revisar».")
    return 2


def cmd_cerrar(args, raiz, cfg: Config, marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    if args.revisar:
        revision.mover_a_revisar(pieza)
        print(f"Entregables movidos a {pieza.revisar} para revisión humana.")
    else:
        ruta = pieza.trabajo / "revision.json"
        try:
            aprobada = json.loads(ruta.read_text(encoding="utf-8")).get("ok") is True
        except (OSError, ValueError, AttributeError):
            aprobada = False
        if not aprobada or not any(pieza.entregables.glob("*.mp4")):
            raise ErrorCLI("No se puede cerrar con --ok: no hay una revisión aprobada de los "
                           "entregables actuales. Ejecuta «render» y «revisar» hasta que dé "
                           "código 0 (o cierra con --revisar).")
        marca_ok = ruta_escribible(pieza, pieza.entregables / MARCA_APROBADO)
        marca_ok.write_text("Aprobada con «cerrar --ok» tras una revisión correcta.\n",
                            encoding="utf-8")
        print(f"Pieza cerrada: {pieza.entregables}")
    print(f"Estado: {estado_pieza(pieza)}")
    return 0


def cmd_reeditar(args, raiz, cfg: Config, marca) -> int:
    pieza = _resolver_pieza(args.pieza, cfg)
    anterior = revision.versionar_entregables(pieza)
    borrar = [pieza.trabajo / n for n in ("montaje.json", "iteraciones.txt", "revision.json")]
    borrar += sorted(pieza.trabajo.glob("subtitulos_*.json"))
    for p in borrar:
        if p.exists():
            ruta_escribible(pieza, p).unlink()
    if anterior:
        print(f"Entregables anteriores guardados en {anterior}")
    print("Montaje, subtítulos y revisión borrados; el análisis se conserva.")
    print(f"Escribe de nuevo {mt.ruta_montaje(pieza)} y ejecuta «validar».")
    return 0


# ---------------------------------------------------------------- argparse

def crear_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m estudio",
        description="Estudio de edición de vídeo: prepara, valida, renderiza y revisa piezas.")
    ap.add_argument("--transcriptor-falso", metavar="JSON",
                    help="(solo pruebas) JSON con [{texto, inicio, fin}] para toda transcripción")
    sub = ap.add_subparsers(dest="comando", metavar="comando", required=True)

    def con_pieza(nombre: str, ayuda: str, funcion) -> argparse.ArgumentParser:
        p = sub.add_parser(nombre, help=ayuda, description=ayuda)
        p.add_argument("pieza", help="ruta de la pieza o nombre dentro de la carpeta de proyectos")
        p.set_defaults(funcion=funcion)
        return p

    p = sub.add_parser("comprobar", help="comprueba FFmpeg, paquetes, Whisper, GPU y Marca/")
    p.set_defaults(funcion=cmd_comprobar)
    p = sub.add_parser("estado", help="lista las piezas y su estado")
    p.set_defaults(funcion=cmd_estado)
    p = sub.add_parser("nueva-pieza", help="crea una pieza con carpetas y plantillas")
    p.add_argument("nombre", help="nombre de la carpeta de la pieza")
    p.set_defaults(funcion=cmd_nueva_pieza)
    con_pieza("preparar", "inventario, normalización, sincronía, guion y análisis", cmd_preparar)
    con_pieza("validar", "valida y ajusta _trabajo/montaje.json", cmd_validar)
    con_pieza("render", "renderiza entregables, subtítulos y proyectos de edición", cmd_render)
    con_pieza("revisar", "control de calidad de los entregables (cuenta iteraciones)",
              cmd_revisar)
    p = con_pieza("cerrar", "cierra la pieza: --ok o --revisar (a entregables/REVISAR)",
                  cmd_cerrar)
    grupo = p.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--ok", action="store_true", help="la pieza está bien")
    grupo.add_argument("--revisar", action="store_true",
                       help="mueve los entregables a entregables/REVISAR")
    con_pieza("reeditar", "guarda los entregables como versión anterior y reinicia el montaje",
              cmd_reeditar)
    return ap


def main(argv: list[str] | None = None) -> int:
    _utf8()
    args = crear_parser().parse_args(argv)
    try:
        raiz = raiz_repo()
        cfg = cargar_config(raiz)
        marca = cargar_marca(raiz / "Marca")
        return args.funcion(args, raiz, cfg, marca)
    except (ErrorCLI, mt.MontajeInvalido, ValueError, FileNotFoundError, RuntimeError,
            RutaProtegida, ffmpeg.ErrorFFmpeg) as e:
        print(f"Error: {e}")
        return 1
    except OSError as e:
        # Windows: el archivo está abierto en otro programa (reproductor, Explorador…).
        ruta = e.filename or "un archivo de la pieza"
        if e.filename2:
            ruta = f"{e.filename} → {e.filename2}"
        print(f"Error: No se pudo escribir o mover {ruta}: ¿está abierto en otro programa? "
              f"Ciérralo y repite. ({e.strerror or e})")
        return 1
    except KeyError as e:
        print(f"Error: {e.args[0] if e.args else e}")
        return 1
