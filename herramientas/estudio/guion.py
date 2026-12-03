"""Lectura del guion y división en escenas."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .rutas import Pieza, ruta_escribible

_CABECERA_ESCENA = re.compile(r"(?im)^\s*(?:escena|esc\.?|scene|sc\.?)\s*(\d+)\b(.*)$")
_CABECERA_NUMERADA = re.compile(r"^\s*(\d+)\s*[.)\-–]\s+(.*)$")
_SEPARADORES_TITULO = " \t-–:."


@dataclass
class EscenaGuion:
    numero: str
    titulo: str
    texto: str


def leer_texto(ruta: Path) -> str:
    ruta = Path(ruta)
    extension = ruta.suffix.lower()
    if extension in (".txt", ".md"):
        datos = ruta.read_bytes()
        try:
            return datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            return datos.decode("cp1252")
    if extension == ".docx":
        return _texto_docx(ruta)
    if extension == ".pdf":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(ruta)).pages)
    raise ValueError(f"Formato de guion no soportado: {ruta.name} (use txt, md, docx o pdf)")


def _texto_docx(ruta: Path) -> str:
    """Párrafos y tablas en el orden del documento. Las tablas (guiones a dos columnas
    AUDIO | VIDEO) se leen fila a fila; cada celda en sus propias líneas y las celdas
    combinadas una sola vez."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(str(ruta))
    lineas: list[str] = []

    def tabla(t: Table) -> None:
        for fila in t.rows:
            vistas: list = []
            for celda in fila.cells:
                if any(celda._tc is v for v in vistas):
                    continue
                vistas.append(celda._tc)
                bloque(celda._tc, celda)

    def bloque(elemento, padre) -> None:
        for hijo in elemento.iterchildren():
            etiqueta = hijo.tag.rsplit("}", 1)[-1]
            if etiqueta == "p":
                lineas.append(Paragraph(hijo, padre).text)
            elif etiqueta == "tbl":
                tabla(Table(hijo, padre))

    bloque(doc.element.body, doc)
    return "\n".join(lineas)


def _cabecera(linea: str, patron: re.Pattern[str]) -> tuple[str, str] | None:
    m = patron.match(linea)
    if m is None:
        return None
    return str(int(m.group(1))), m.group(2).strip(_SEPARADORES_TITULO)


def dividir_escenas(texto: str) -> list[EscenaGuion]:
    lineas = texto.splitlines()
    # Un guion usa un solo estilo de cabecera: si hay "ESCENA N", las líneas
    # numeradas del cuerpo no deben dividir.
    if any(_CABECERA_ESCENA.match(linea) for linea in lineas):
        patron = _CABECERA_ESCENA
    else:
        patron = _CABECERA_NUMERADA
    escenas: list[EscenaGuion] = []
    actual: tuple[str, str, list[str]] | None = None
    for linea in lineas:
        cabecera = _cabecera(linea, patron)
        if cabecera is not None:
            if actual is not None:
                escenas.append(EscenaGuion(actual[0], actual[1], "\n".join(actual[2]).strip()))
            actual = (cabecera[0], cabecera[1], [])
        elif actual is not None:
            actual[2].append(linea)
    if actual is not None:
        escenas.append(EscenaGuion(actual[0], actual[1], "\n".join(actual[2]).strip()))
    if not escenas:
        escenas.append(EscenaGuion(numero="1", titulo="", texto=texto.strip()))
    return escenas


def procesar_guion(pieza: Pieza) -> list[EscenaGuion]:
    guion = pieza.guion()
    if guion is None:
        raise FileNotFoundError(
            f"No hay guion en {pieza.raiz} (se esperaba un archivo que empiece por «guion»: "
            f"guion.txt, guion.md, guion.docx o guion.pdf)")
    escenas = dividir_escenas(leer_texto(guion))
    destino = ruta_escribible(pieza, pieza.trabajo / "guion.json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    datos = {"archivo": guion.name, "escenas": [asdict(e) for e in escenas]}
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return escenas
