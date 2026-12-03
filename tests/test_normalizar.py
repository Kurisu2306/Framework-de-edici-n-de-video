import os

from estudio import ffmpeg, normalizar as modulo
from estudio.config import Config
from estudio.inventario import Camara, Clip, Inventario, crear_inventario
from estudio.normalizar import fps_salida, normalizar
from sinteticos import crear_pieza, crear_toma


def _inv_con_fps(*fps):
    cams = {}
    for i, f in enumerate(fps):
        cams[f"o{i}"] = Camara(ruta=None, ancho=1, alto=1, fps=f, duracion=1.0,
                               vfr=False, orientacion="horizontal")
    return Inventario(clips=[Clip("E01_T01", "1", "1", cams, {}, "o0")])


def test_fps_salida():
    assert fps_salida(_inv_con_fps(25.0)) == 25
    assert fps_salida(_inv_con_fps(50.0, 25.0)) == 25
    assert fps_salida(_inv_con_fps(29.97)) == 30
    assert fps_salida(_inv_con_fps(60.0)) == 30
    assert fps_salida(_inv_con_fps(25.0, 29.97, 30.0)) == 30
    assert fps_salida(Inventario()) == 30


def _sonda(ruta):
    v = next(s for s in ffmpeg.sondear(ruta)["streams"] if s["codec_type"] == "video")
    return v


def test_normalizar_vfr_a_cfr(tmp):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    crear_toma(pieza.bruto / "E01_T01_H.mp4", 320, 180, 3.0, vfr=True)
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    assert inv.clips[0].camaras["horizontal"].vfr
    res = normalizar(pieza, inv)
    cam = res.clips[0].camaras["horizontal"]
    assert cam.normalizado == pieza.trabajo / "normalizado" / "E01_T01_horizontal.mp4"
    assert cam.proxy == pieza.trabajo / "proxies" / "E01_T01_horizontal.mp4"
    info = ffmpeg.sondear(cam.normalizado)
    v = _sonda(cam.normalizado)
    assert v["r_frame_rate"] == v["avg_frame_rate"] == "30/1"
    assert abs(float(info["format"]["duration"]) - 3.0) <= 0.1
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert a["codec_name"] == "aac" and a["sample_rate"] == "48000"
    p = _sonda(cam.proxy)
    assert min(p["width"], p["height"]) <= 360


def test_normalizar_usa_cache(tmp, monkeypatch):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    normalizar(pieza, inv)
    llamadas = []
    original = ffmpeg.ejecutar
    monkeypatch.setattr(modulo.ffmpeg, "ejecutar",
                        lambda *a, **k: (llamadas.append(a), original(*a, **k))[1])
    res = normalizar(pieza, inv)
    assert llamadas == []
    cam = res.clips[0].camaras["horizontal"]
    assert cam.normalizado.exists() and cam.proxy.exists()


def test_normalizar_rehace_si_origen_mas_nuevo(tmp, monkeypatch):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    normalizar(pieza, inv)
    src = inv.clips[0].camaras["horizontal"].ruta
    futuro = os.stat(src).st_mtime + 100
    os.utime(src, (futuro, futuro))
    llamadas = []
    original = ffmpeg.ejecutar
    monkeypatch.setattr(modulo.ffmpeg, "ejecutar",
                        lambda *a, **k: (llamadas.append(a), original(*a, **k))[1])
    normalizar(pieza, inv)
    assert len(llamadas) == 2


def test_normalizar_sin_audio_y_vertical(tmp):
    pieza = crear_pieza(tmp, camaras=("vertical",), escenas=1, tomas=1)
    src = pieza.bruto / "E01_T01_V.mp4"
    sa = pieza.raiz / "sin_audio.mp4"
    ffmpeg.ejecutar(["-f", "lavfi", "-i", "testsrc2=size=180x320:rate=25:duration=2",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(sa)])
    src.unlink()
    sa.rename(src)
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    res = normalizar(pieza, inv)
    cam = res.clips[0].camaras["vertical"]
    info = ffmpeg.sondear(cam.normalizado)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    v = _sonda(cam.normalizado)
    assert v["r_frame_rate"] == "25/1" and v["height"] > v["width"]
