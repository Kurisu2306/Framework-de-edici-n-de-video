"""Rutas de una pieza y protección del material original."""
from __future__ import annotations

from pathlib import Path

EXTENSIONES_GUION = ("txt", "md", "docx", "pdf")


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
        for ext in EXTENSIONES_GUION:
            candidato = self.raiz / f"guion.{ext}"
            if candidato.exists():
                return candidato
        return None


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
    for ext in EXTENSIONES_GUION:
        if destino_r == (raiz / f"guion.{ext}"):
            raise RutaProtegida(f"El guion es de solo lectura: {destino}")
    return destino_r
