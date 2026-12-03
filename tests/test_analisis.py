import json
import os

from estudio import analisis as modulo
from estudio.analisis import (Palabra, analizar_audio, analizar_clip,
                              analizar_pieza, cargar_analisis)
from estudio.config import Config
from estudio.ffmpeg import ejecutar
from estudio.inventario import crear_inventario
from estudio.normalizar import normalizar
from sinteticos import crear_pieza, crear_toma

PALABRAS = [Palabra("hola", 0.1, 0.4, 0.9), Palabra("mundo", 0.5, 0.9, 0.8)]


class TranscriptorFalso:
    def __init__(self):
        self.llamadas = []

    def transcribir(self, audio):
        self.llamadas.append(audio)
        return list(PALABRAS)


def _preparar(tmp, **kw):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1, **kw)
    inv = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    return pieza, inv


def test_analizar_clip_estructura(tmp):
    pieza, inv = _preparar(tmp)
    clip = inv.clips[0]
    r = analizar_clip(pieza, clip, TranscriptorFalso())
    claves = {"id", "escena", "toma", "duracion", "palabras", "texto",
              "silencios", "planos", "fotogramas"}
    assert claves <= set(r)
    en_disco = json.loads(
        (pieza.trabajo / "analisis" / "E01_T01.json").read_text(encoding="utf-8"))
    assert en_disco == r
    assert r["id"] == "E01_T01" and r["escena"] == "1" and r["toma"] == "1"
    assert r["texto"] == "hola mundo"
    assert r["palabras"][0] == {"texto": "hola", "inicio": 0.1, "fin": 0.4, "prob": 0.9}
    assert abs(r["duracion"] - 3.0) < 0.1
    assert r["planos"] and r["fotogramas"]
    assert len(r["fotogramas"]) <= 40
    for f in r["fotogramas"]:
        assert (pieza.raiz / f["ruta"]).exists()


def test_silencios_detectados(tmp):
    pieza, inv = _preparar(tmp)
    ruta = pieza.bruto / "E01_T01_H.mp4"
    ejecutar(["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=3",
              "-f", "lavfi", "-i",
              "anoisesrc=d=3:a=0.5:r=48000,volume=enable='between(t,1,2)':volume=0",
              "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
              "-c:a", "aac", ruta])
    inv = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    r = analizar_clip(pieza, inv.clips[0], TranscriptorFalso())
    assert len(r["silencios"]) == 1
    ini, fin = r["silencios"][0]
    assert abs(ini - 1.0) <= 0.1 and abs(fin - 2.0) <= 0.1


def test_analisis_usa_cache(tmp):
    pieza, inv = _preparar(tmp)
    tr = TranscriptorFalso()
    r1 = analizar_clip(pieza, inv.clips[0], tr)
    r2 = analizar_clip(pieza, inv.clips[0], tr)
    assert len(tr.llamadas) == 1
    assert r1 == r2
    # se reanaliza si la fuente es más nueva
    src = inv.clips[0].camaras["horizontal"].ruta
    futuro = os.stat(src).st_mtime + 100
    os.utime(src, (futuro, futuro))
    analizar_clip(pieza, inv.clips[0], tr)
    assert len(tr.llamadas) == 2


def test_audio_y_pieza(tmp):
    pieza, inv = _preparar(tmp)
    crear_toma(pieza.bruto / "x.mp4", 160, 90, 2.0)
    ejecutar(["-i", pieza.bruto / "x.mp4", "-vn", pieza.locucion / "vo.wav"])
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    inv = normalizar(pieza, inv)
    tr = TranscriptorFalso()
    res = analizar_pieza(pieza, inv, tr)
    ids = {d["id"] for d in res}
    assert ids == {"E01_T01", "locucion/vo.wav"}
    vo = next(d for d in res if d["id"] == "locucion/vo.wav")
    assert "planos" not in vo and "fotogramas" not in vo
    assert (pieza.trabajo / "analisis" / "locucion_vo.json").exists()
    assert set(cargar_analisis(pieza)) == ids
    n = len(tr.llamadas)
    analizar_pieza(pieza, inv, tr)
    assert len(tr.llamadas) == n


def test_whisper_construccion_perezosa():
    t = modulo.TranscriptorWhisper("small", "cpu")
    assert t._modelo is None


def test_registrar_dlls_nvidia(tmp_path, monkeypatch):
    import os
    import sys
    from estudio.analisis import registrar_dlls_nvidia
    for paquete in ("cublas", "cudnn"):
        (tmp_path / "nvidia" / paquete / "bin").mkdir(parents=True)
    (tmp_path / "nvidia" / "otro").mkdir()            # sin bin/: se ignora
    monkeypatch.setattr(sys, "platform", "linux")
    assert registrar_dlls_nvidia([tmp_path]) == []    # fuera de Windows no hace nada
    llamadas = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(os, "add_dll_directory", llamadas.append, raising=False)
    monkeypatch.setenv("PATH", "original")
    res = registrar_dlls_nvidia([tmp_path, tmp_path])
    esperado = [tmp_path / "nvidia" / "cublas" / "bin", tmp_path / "nvidia" / "cudnn" / "bin"]
    assert res == esperado
    assert llamadas == [str(d) for d in esperado]
    assert os.environ["PATH"].endswith("original")
    assert str(esperado[0]) in os.environ["PATH"]
