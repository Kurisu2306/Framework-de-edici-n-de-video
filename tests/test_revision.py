"""Revisión de calidad automática (pieza sintética, sin red ni Whisper)."""
import json
from pathlib import Path

import pytest

from estudio.analisis import Palabra
from estudio.config import Config, cargar_marca
from estudio.ffmpeg import ejecutar
from estudio.inventario import crear_inventario
from estudio.montaje import Corte, Montaje, TramoLocucion, VersionMontaje
from estudio.normalizar import fps_salida, normalizar
from estudio.render import render_entregable
from estudio.revision import (contar_iteracion, mover_a_revisar, revisar_entregable,
                              revisar_todo, similitud_guion, versionar_entregables)
from estudio.sincronizar import sincronizar
from sinteticos import crear_marca, crear_pieza

SUBS = [{"texto": "hola", "inicio": 0.2, "fin": 0.6},
        {"texto": "mundo", "inicio": 0.7, "fin": 1.1},
        {"texto": "adiós", "inicio": 2.2, "fin": 2.6}]
GUION = "ESCENA 1. (Plano general) Hola mundo, adiós."


class TranscriptorFalso:
    def __init__(self, texto):
        self.texto = texto

    def transcribir(self, audio):
        return [Palabra(w, i * 0.4, i * 0.4 + 0.3, 1.0)
                for i, w in enumerate(self.texto.split())]


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("revision")
    pieza = crear_pieza(tmp, escenas=2, tomas=1)
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    inv = sincronizar(normalizar(pieza, inv))
    pieza.trabajo.mkdir(parents=True, exist_ok=True)
    (pieza.trabajo / "subtitulos_completa.json").write_text(
        json.dumps(SUBS, ensure_ascii=False), encoding="utf-8")
    version = VersionMontaje(cortes=[Corte("E01_T01", 0.5, 2.0), Corte("E02_T01", 0.3, 1.8)])
    montaje = Montaje(versiones={"completa": version})
    marca = cargar_marca(crear_marca(tmp))
    destino = pieza.entregables / "completa_9x16.mp4"
    render_entregable(pieza, inv, montaje, "completa", "9x16", marca, fps_salida(inv), destino)
    return {"tmp": tmp, "pieza": pieza, "montaje": montaje, "version": version,
            "destino": destino}


def test_revision_ok(base):
    r = revisar_entregable(base["pieza"], base["destino"], base["version"], "completa",
                           "9x16", TranscriptorFalso("hola mundo adiós"), GUION, 1.0)
    assert r["problemas"] == [] and r["ok"] is True
    assert r["resolucion"] == [1080, 1920]
    assert r["similitud_guion"] == pytest.approx(1.0)
    assert -15 <= r["lufs"] <= -13 and r["true_peak"] <= -0.9
    # 2 bordes internos... 1 corte interno x2 + 3 palabras (2 grupos) + cortinilla
    assert len(r["fotogramas"]) == 2 + 2 + 1
    for f in r["fotogramas"]:
        assert Path(f).is_file() and "revision" in Path(f).parts


def test_revision_detecta_volumen(base):
    bajo = base["pieza"].trabajo / "bajo_completa_9x16.mp4"
    ejecutar(["-i", base["destino"], "-c:v", "copy", "-af", "volume=-16dB", bajo])
    r = revisar_entregable(base["pieza"], bajo, base["version"], "completa", "9x16",
                           TranscriptorFalso("hola mundo adiós"), GUION, 1.0)
    assert not r["ok"] and any("volumen" in p for p in r["problemas"])


def test_revision_detecta_duracion(base):
    v30 = VersionMontaje(cortes=base["version"].cortes)
    r = revisar_entregable(base["pieza"], base["destino"], v30, "30s", "9x16",
                           TranscriptorFalso("hola mundo adiós"), GUION, 1.0)
    # el render dura ~4 s: pasa 30s; un límite artificial no existe -> forzamos con 3 s
    assert not any("duración" in p for p in r["problemas"])
    import estudio.revision as rev
    orig = rev.limite_version
    rev.limite_version = lambda n: 3.0
    try:
        r = revisar_entregable(base["pieza"], base["destino"], v30, "30s", "9x16",
                               TranscriptorFalso("hola mundo adiós"), GUION, 1.0)
    finally:
        rev.limite_version = orig
    assert not r["ok"] and any("duración" in p for p in r["problemas"])


def test_revision_detecta_resolucion_y_guion(base):
    r = revisar_entregable(base["pieza"], base["destino"], base["version"], "completa",
                           "16x9", TranscriptorFalso("otra cosa distinta del todo"), GUION, 1.0)
    assert any("resolución" in p for p in r["problemas"])
    assert any("guion" in p for p in r["problemas"])


def test_similitud_guion():
    assert similitud_guion("hola qué tal", "Hola, que tal.") == 1.0
    assert similitud_guion("", "hola") is None
    assert similitud_guion("hola", "(plano) hola amigos") == 1.0
    assert similitud_guion("uno dos", "tres cuatro") == 0.0


def test_revisar_todo(base):
    pieza = base["pieza"]
    (pieza.entregables / "completa.srt").write_text("x", encoding="utf-8")
    res = revisar_todo(pieza, base["montaje"], TranscriptorFalso("hola mundo adiós"),
                       GUION, 1.0)
    assert set(res["entregables"]) == {"completa_9x16.mp4"}
    guardado = json.loads((pieza.trabajo / "revision.json").read_text(encoding="utf-8"))
    assert guardado["ok"] is True and "completa_9x16.mp4" in guardado["entregables"]


def test_iteraciones(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    assert contar_iteracion(pieza) == 1
    assert contar_iteracion(pieza) == 2


def test_mover_a_revisar(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    pieza.entregables.mkdir(parents=True)
    (pieza.entregables / "a.mp4").write_text("a")
    (pieza.entregables / "a.srt").write_text("b")
    mover_a_revisar(pieza)
    assert sorted(p.name for p in pieza.revisar.iterdir()) == ["a.mp4", "a.srt"]
    assert [p.name for p in pieza.entregables.iterdir()] == ["REVISAR"]


def test_versionar_entregables(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    versionar_entregables(pieza)  # no existe: no-op
    for n in (1, 2):
        pieza.entregables.mkdir()
        (pieza.entregables / "x.txt").write_text(str(n))
        versionar_entregables(pieza)
    assert not pieza.entregables.exists()
    assert (pieza.raiz / "entregables_v1" / "x.txt").read_text() == "1"
    assert (pieza.raiz / "entregables_v2" / "x.txt").read_text() == "2"
