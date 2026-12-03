"""Rutas de una pieza y protección del material original."""
from __future__ import annotations

import unicodedata
from pathlib import Path

EXTENSIONES_GUION = ("txt", "md", "docx", "pdf")
# Frase de la plantilla que crea «nueva-pieza»: un guion que la contiene no está escrito.
MARCA_PLANTILLA = "Escribe aquí lo que se dice en la escena"


def _normal(nombre: str) -> str:
    """Minúsculas y sin tildes: «GUIÓN v2.DOCX» → «guion v2.docx»."""
    t = unicodedata.normalize("NFD", nombre.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def es_guion(nombre: str) -> bool:
    """Archivo cuyo nombre empieza por «guion»/«guión» (sin distinguir mayúsculas ni
    tildes) con una extensión de guion admitida."""
    n = _normal(nombre)
    return n.startswith("guion") and n.rpartition(".")[2] in EXTENSIONES_GUION


def buscar_guion(raiz: Path) -> tuple[Path | None, str | None]:
    """(guion, aviso). Prefiere «guion.<ext>» (txt, md, docx, pdf en ese orden); si no,
    el primero por orden alfabético de los guion*.* y avisa de cuál se usa."""
    raiz = Path(raiz)
    if not raiz.is_dir():
        return None, None
    candidatos = sorted((p for p in raiz.iterdir() if p.is_file() and es_guion(p.name)),
                        key=lambda p: (_normal(p.name), p.name))
    if not candidatos:
        return None, None
    plantillas = [p for p in candidatos if es_plantilla(p)]
    if plantillas:
        candidatos = [p for p in candidatos if p not in plantillas]
        nombres = ", ".join(p.name for p in plantillas)
        if not candidatos:
            return None, (f"{nombres} sigue siendo la plantilla de ejemplo: escribe ahí el "
                          f"guion de verdad o pon el vuestro y borra la plantilla.")
        elegido, aviso = _elegir(candidatos)
        nota = f"Se ignora {nombres} porque es la plantilla de ejemplo; se usa «{elegido.name}»."
        return elegido, f"{nota} {aviso}" if aviso else nota
    return _elegir(candidatos)


def es_plantilla(ruta: Path) -> bool:
    """Guion de texto que aún es la plantilla de «nueva-pieza» sin rellenar."""
    if ruta.suffix.lower() not in (".txt", ".md"):
        return False
    try:
        return MARCA_PLANTILLA in ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _elegir(candidatos: list[Path]) -> tuple[Path, str | None]:
    exactos = [p for p in candidatos if _normal(p.stem) == "guion"]
    if exactos:
        orden = {ext: i for i, ext in enumerate(EXTENSIONES_GUION)}
        return min(exactos, key=lambda p: orden[_normal(p.suffix)[1:]]), None
    elegido = candidatos[0]
    aviso = None
    if len(candidatos) > 1:
        aviso = (f"Hay varios guiones ({', '.join(p.name for p in candidatos)}); se usa "
                 f"«{elegido.name}». Si no es el bueno, renombra el correcto a guion"
                 f"{elegido.suffix.lower()}.")
    return elegido, aviso


class RutaProtegida(Exception):
    """Se intentó escribir en una ruta que no se puede modificar."""


class Pieza:
    def __init__(self, raiz: Path):
        self.raiz = Path(raiz)

    @property
    def bruto(self) -> Path:
        return self.raiz / "bruto"

    @property
    def locucion(self) -> Path:
        return self.raiz / "locucion"

    @property
    def musica(self) -> Path:
        return self.raiz / "musica"

    @property
    def trabajo(self) -> Path:
        return self.raiz / "_trabajo"

    @property
    def entregables(self) -> Path:
        return self.raiz / "entregables"

    @property
    def revisar(self) -> Path:
        return self.entregables / "REVISAR"

    @property
    def informe(self) -> Path:
        return self.raiz / "INFORME.md"

    @property
    def notas(self) -> Path:
        return self.raiz / "notas.txt"

    def guion(self) -> Path | None:
        return buscar_guion(self.raiz)[0]


def _dentro(ruta: Path, carpeta: Path) -> bool:
    return ruta == carpeta or carpeta in ruta.parents


def ruta_escribible(pieza: Pieza, destino: Path) -> Path:
    """Devuelve `destino` resuelto o lanza RutaProtegida si no se puede escribir."""
    raiz = pieza.raiz.resolve()
    destino_r = Path(destino).resolve()
    if not _dentro(destino_r, raiz):
        raise RutaProtegida(f"Ruta fuera de la pieza, no se puede escribir: {destino}")
    for carpeta in (pieza.bruto, pieza.locucion, pieza.musica):
        if _dentro(destino_r, carpeta.resolve()):
            raise RutaProtegida(
                f"Ruta protegida (material original, no se modifica): {destino}")
    if destino_r.parent == raiz and es_guion(destino_r.name):
        raise RutaProtegida(f"El guion es de solo lectura: {destino}")
    return destino_r
