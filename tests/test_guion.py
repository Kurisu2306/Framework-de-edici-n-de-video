import json

import pytest
from docx import Document
from pypdf import PdfWriter

from estudio.guion import EscenaGuion, dividir_escenas, leer_texto, procesar_guion
from estudio.rutas import Pieza


def test_dividir_escenas_formato_escena():
    texto = ("ESCENA 1 – EXT. PLAYA\nVOZ EN OFF: hola\n"
             "ESCENA 2\nPlano de producto\n")
    escenas = dividir_escenas(texto)
    assert len(escenas) == 2
    assert escenas[0].numero == "1"
    assert escenas[0].titulo == "EXT. PLAYA"
    assert "hola" in escenas[0].texto
    assert escenas[1].numero == "2"
    assert escenas[1].titulo == ""
    assert escenas[1].texto == "Plano de producto"


def test_dividir_numerado():
    texto = "1. Intro\nBienvenidos\n2. Producto\nEl mejor\n"
    escenas = dividir_escenas(texto)
    assert len(escenas) == 2
    assert [e.numero for e in escenas] == ["1", "2"]
    assert escenas[0].titulo == "Intro"
    assert escenas[0].texto == "Bienvenidos"


def test_sin_cabeceras():
    escenas = dividir_escenas("Todo el guion\nen un bloque")
    assert escenas == [EscenaGuion(numero="1", titulo="", texto="Todo el guion\nen un bloque")]


def test_descarta_texto_antes_de_la_primera_escena():
    texto = "Notas del cliente\nESCENA 1 – Inicio\nhola\n"
    escenas = dividir_escenas(texto)
    assert len(escenas) == 1
    assert escenas[0].texto == "hola"


def test_numero_sin_ceros_a_la_izquierda():
    escenas = dividir_escenas("ESCENA 01 – A\nuno\nESC. 010 - B\ndos\n")
    assert [e.numero for e in escenas] == ["1", "10"]
    assert escenas[1].titulo == "B"


def test_leer_txt_utf8_y_bom(tmp):
    ruta = tmp / "guion.txt"
    ruta.write_bytes("﻿ESCENA 1 – Niño ñandú\n".encode("utf-8"))
    assert leer_texto(ruta) == "ESCENA 1 – Niño ñandú\n"


def test_leer_txt_cp1252_fallback(tmp):
    ruta = tmp / "guion.txt"
    ruta.write_bytes("ESCENA 1 – Corazón".encode("cp1252"))
    assert leer_texto(ruta) == "ESCENA 1 – Corazón"


def test_leer_docx(tmp):
    ruta = tmp / "guion.docx"
    doc = Document()
    doc.add_paragraph("ESCENA 1 – EXT. CALLE")
    doc.add_paragraph("VOZ EN OFF: hola")
    doc.save(str(ruta))
    texto = leer_texto(ruta)
    assert texto == "ESCENA 1 – EXT. CALLE\nVOZ EN OFF: hola"


def test_leer_pdf_sin_texto(tmp):
    ruta = tmp / "guion.pdf"
    escritor = PdfWriter()
    escritor.add_blank_page(width=200, height=200)
    with open(ruta, "wb") as f:
        escritor.write(f)
    assert leer_texto(ruta) == ""


def test_extension_no_soportada(tmp):
    ruta = tmp / "guion.odt"
    ruta.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="no soportado"):
        leer_texto(ruta)


def test_procesar_guion_escribe_json(tmp):
    pieza = Pieza(tmp)
    pieza.raiz.mkdir(exist_ok=True)
    (pieza.raiz / "guion.txt").write_text(
        "ESCENA 01 – Playa\nVOZ EN OFF: ¡Hola ñandú!\n", encoding="utf-8")
    escenas = procesar_guion(pieza)
    assert escenas == [EscenaGuion(numero="1", titulo="Playa", texto="VOZ EN OFF: ¡Hola ñandú!")]
    datos = json.loads((pieza.trabajo / "guion.json").read_text(encoding="utf-8"))
    assert datos == {
        "archivo": "guion.txt",
        "escenas": [{"numero": "1", "titulo": "Playa", "texto": "VOZ EN OFF: ¡Hola ñandú!"}],
    }
    assert "ñandú" in (pieza.trabajo / "guion.json").read_text(encoding="utf-8")


def test_procesar_guion_sin_archivo(tmp):
    pieza = Pieza(tmp)
    with pytest.raises(FileNotFoundError, match="guion"):
        procesar_guion(pieza)


def test_lineas_numeradas_en_cuerpo_no_dividen():
    texto = ("ESCENA 1 – Oferta\nVOZ: precio\n19.99 – oferta\n"
             "2024 - ventas récord\n1) beneficio\nESCENA 2\nfin\n")
    escenas = dividir_escenas(texto)
    assert [e.numero for e in escenas] == ["1", "2"]
    assert "2024 - ventas récord" in escenas[0].texto
    assert "1) beneficio" in escenas[0].texto
    assert escenas[1].texto == "fin"


def test_leer_docx_con_tabla_audio_video(tmp):
    """Guion a dos columnas (AUDIO | VIDEO) en una tabla de Word, en orden del documento."""
    ruta = tmp / "guion.docx"
    doc = Document()
    doc.add_paragraph("Anuncio SolPlus")
    tabla = doc.add_table(rows=3, cols=2)
    for fila, (audio, video) in enumerate([("AUDIO", "VIDEO"),
                                           ("ESCENA 1 – Gancho\n¿Te proteges bien?", "Playa"),
                                           ("ESCENA 2\nPídelo hoy", "Bote en la toalla")]):
        tabla.cell(fila, 0).text = audio
        tabla.cell(fila, 1).text = video
    doc.add_paragraph("Fin del guion")
    doc.save(str(ruta))
    texto = leer_texto(ruta)
    assert texto.splitlines() == ["Anuncio SolPlus", "AUDIO", "VIDEO", "ESCENA 1 – Gancho",
                                  "¿Te proteges bien?", "Playa", "ESCENA 2", "Pídelo hoy",
                                  "Bote en la toalla", "Fin del guion"]
    escenas = dividir_escenas(texto)
    assert [e.numero for e in escenas] == ["1", "2"]
    assert "¿Te proteges bien?" in escenas[0].texto


def test_leer_docx_celdas_combinadas_una_vez(tmp):
    ruta = tmp / "g.docx"
    doc = Document()
    tabla = doc.add_table(rows=1, cols=2)
    tabla.cell(0, 0).merge(tabla.cell(0, 1)).text = "ESCENA 1 – todo junto"
    doc.save(str(ruta))
    assert leer_texto(ruta) == "ESCENA 1 – todo junto"


@pytest.mark.parametrize("nombres,esperado,aviso", [
    (["Guion.docx"], "Guion.docx", False),
    (["GUIÓN_v3_final.docx"], "GUIÓN_v3_final.docx", False),
    (["guion_v2.pdf", "guion.txt"], "guion.txt", False),
    (["Guión anuncio.pdf", "guion v2.docx"], "Guión anuncio.pdf", True),
    (["guion.json", "notas.txt", "~$guion.docx"], None, False),
])
def test_buscar_guion(tmp, nombres, esperado, aviso):
    from estudio.rutas import buscar_guion, ruta_escribible, RutaProtegida
    pieza = Pieza(tmp / "P")
    pieza.raiz.mkdir()
    for n in nombres:
        (pieza.raiz / n).write_text("ESCENA 1\nhola", encoding="utf-8")
    ruta, msg = buscar_guion(pieza.raiz)
    if esperado is None:
        assert ruta is None and pieza.guion() is None
        return
    assert ruta.name == esperado and pieza.guion().name == esperado
    assert (msg is not None) == aviso
    if aviso:
        assert esperado in msg
    for n in nombres:   # todos los candidatos a guion son de solo lectura
        if n.lower().endswith((".txt", ".docx", ".pdf", ".md")) and "guion" in n.lower() \
                .replace("ó", "o"):
            with pytest.raises(RutaProtegida):
                ruta_escribible(pieza, pieza.raiz / n)


def test_buscar_guion_ignora_plantilla(tmp):
    from estudio.cli import PLANTILLA_GUION
    from estudio.rutas import MARCA_PLANTILLA, buscar_guion
    assert MARCA_PLANTILLA in PLANTILLA_GUION
    raiz = tmp / "P"
    raiz.mkdir()
    (raiz / "guion.txt").write_text(PLANTILLA_GUION, encoding="utf-8")
    ruta, msg = buscar_guion(raiz)
    assert ruta is None and "plantilla" in msg and Pieza(raiz).guion() is None
    (raiz / "Guión anuncio.docx").write_bytes(b"x")
    ruta, msg = buscar_guion(raiz)
    assert ruta.name == "Guión anuncio.docx" and "guion.txt" in msg
    (raiz / "guion.txt").write_text("ESCENA 1\nHola de verdad", encoding="utf-8")
    ruta, msg = buscar_guion(raiz)
    assert ruta.name == "guion.txt" and msg is None
