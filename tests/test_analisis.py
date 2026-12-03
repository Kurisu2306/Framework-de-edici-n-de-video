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
    assert (pieza.trabajo / "analisis" / "locucion_vo_wav.json").exists()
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


def test_json_danado_y_parciales_no_rompen(tmp, capsys):
    """Una sesión cortada a medias: JSON truncado y restos .parcial → se reanaliza."""
    pieza, inv = _preparar(tmp)
    tr = TranscriptorFalso()
    analizar_clip(pieza, inv.clips[0], tr)
    ruta = pieza.trabajo / "analisis" / "E01_T01.json"
    ruta.write_text(ruta.read_text(encoding="utf-8")[:40], encoding="utf-8")  # truncado
    (pieza.trabajo / "analisis" / "E01_T01.parcial.json").write_text("{", encoding="utf-8")
    (pieza.trabajo / "audio" / "E01_T01.parcial.wav").write_bytes(b"RIFF")
    assert cargar_analisis(pieza) == {}
    assert "dañado" in capsys.readouterr().out
    r = analizar_clip(pieza, inv.clips[0], tr)
    assert len(tr.llamadas) == 2 and r["texto"] == "hola mundo"
    assert set(cargar_analisis(pieza)) == {"E01_T01"}


def test_wav_interrumpido_no_queda_como_vigente(tmp, monkeypatch):
    pieza, inv = _preparar(tmp)
    original = modulo.ffmpeg.ejecutar

    def corta(args, cwd=None):
        original(args, cwd)          # escribe el archivo... y la sesión se corta
        raise KeyboardInterrupt

    monkeypatch.setattr(modulo.ffmpeg, "ejecutar", corta)
    try:
        analizar_clip(pieza, inv.clips[0], TranscriptorFalso())
    except KeyboardInterrupt:
        pass
    assert not list((pieza.trabajo / "audio").glob("*.wav"))


def test_locuciones_mismo_nombre_no_se_pisan(tmp):
    pieza, inv = _preparar(tmp)
    crear_toma(pieza.bruto / "x.mp4", 160, 90, 2.0)
    ejecutar(["-i", pieza.bruto / "x.mp4", "-vn", pieza.locucion / "vo.wav"])
    ejecutar(["-i", pieza.bruto / "x.mp4", "-vn", "-t", "1", pieza.locucion / "vo.mp3"])
    inv = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    analizar_pieza(pieza, inv, TranscriptorFalso())
    assert (pieza.trabajo / "analisis" / "locucion_vo_wav.json").is_file()
    assert (pieza.trabajo / "analisis" / "locucion_vo_mp3.json").is_file()
    assert {"locucion/vo.wav", "locucion/vo.mp3"} <= set(cargar_analisis(pieza))


class _ModeloFalso:
    creados = []

    def __init__(self, nombre, device, compute_type):
        _ModeloFalso.creados.append((nombre, device, compute_type))
        if device == "cuda":
            raise RuntimeError("CUDA failed with error out of memory")

    def transcribe(self, audio, **kw):
        palabra = type("W", (), {"word": " hola", "start": 0.1, "end": 0.4,
                                 "probability": 0.9})
        return [type("S", (), {"words": [palabra]})], None


def test_whisper_gpu_sin_memoria_pasa_a_cpu(monkeypatch, capsys, tmp):
    import sys
    import types
    falso = types.ModuleType("faster_whisper")
    falso.WhisperModel = _ModeloFalso
    monkeypatch.setitem(sys.modules, "faster_whisper", falso)
    _ModeloFalso.creados = []
    t = modulo.TranscriptorWhisper("large-v3", "cuda")
    palabras = t.transcribir(tmp / "a.wav")
    assert [p.texto for p in palabras] == ["hola"]
    assert _ModeloFalso.creados == [("large-v3", "cuda", "float16"), ("small", "cpu", "int8")]
    assert "CPU" in capsys.readouterr().out
    # otros errores no se ocultan
    t2 = modulo.TranscriptorWhisper("small", "cpu")
    monkeypatch.setattr(_ModeloFalso, "transcribe",
                        lambda self, a, **kw: (_ for _ in ()).throw(ValueError("x")))
    import pytest
    with pytest.raises(ValueError):
        t2.transcribir(tmp / "a.wav")
