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


def test_normalizar_limita_4k_a_1920(tmp, monkeypatch):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    crear_toma(pieza.bruto / "E01_T01_H.mp4", 2560, 1440, 1.0)
    crear_toma(pieza.bruto / "E02_T01_V.mp4", 1440, 2560, 1.0)
    presets = []
    original = ffmpeg.ejecutar
    monkeypatch.setattr(modulo.ffmpeg, "ejecutar", lambda a, cwd=None: (
        presets.append(a[a.index("-preset") + 1]), original(a, cwd))[1])
    res = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    h = _sonda(res.clips[0].camaras["horizontal"].normalizado)
    v = _sonda(res.clips[1].camaras["vertical"].normalizado)
    assert (h["width"], h["height"]) == (1920, 1080)
    assert (v["width"], v["height"]) == (1080, 1920)
    assert set(presets) == {"veryfast"}


def test_normalizar_no_amplia(tmp):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    res = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    v = _sonda(res.clips[0].camaras["horizontal"].normalizado)
    assert (v["width"], v["height"]) == (320, 180)


def test_aviso_espacio(tmp, monkeypatch):
    import collections
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    total = sum(p.stat().st_size for p in pieza.bruto.iterdir())
    Uso = collections.namedtuple("Uso", "total used free")
    monkeypatch.setattr(modulo.shutil, "disk_usage", lambda p: Uso(0, 0, 3 * total))
    assert modulo.aviso_espacio(pieza) is None
    monkeypatch.setattr(modulo.shutil, "disk_usage", lambda p: Uso(0, 0, 3 * total - 1))
    assert "poco espacio" in modulo.aviso_espacio(pieza)


def _hlg(ruta, ancho=320, alto=180):
    ffmpeg.ejecutar(["-f", "lavfi", "-i", f"testsrc2=size={ancho}x{alto}:rate=30:duration=1",
                     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                     "-color_primaries", "bt2020", "-color_trc", "arib-std-b67",
                     "-colorspace", "bt2020nc", str(ruta)])


def test_hdr_detectado_y_json_compatible(tmp):
    from estudio.inventario import Inventario
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    (pieza.bruto / "E01_T01_H.mp4").unlink()
    _hlg(pieza.bruto / "E01_T01_H.mp4")
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    assert inv.clips[0].camaras["horizontal"].hdr is True
    ruta = tmp / "inv.json"
    inv.guardar(ruta)
    assert Inventario.cargar(ruta) == inv
    # inventarios antiguos (sin «hdr») siguen cargando
    import json
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    del datos["clips"][0]["camaras"]["horizontal"]["hdr"]
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    assert Inventario.cargar(ruta).clips[0].camaras["horizontal"].hdr is False
    sdr = crear_pieza(tmp / "sdr", camaras=("horizontal",), escenas=1, tomas=1)
    assert crear_inventario(sdr, Config(proyectos=tmp)).clips[0].camaras["horizontal"].hdr \
        is False


def test_hdr_convertido_a_bt709(tmp):
    import pytest
    if not modulo.tiene_zscale():
        pytest.skip("ffmpeg sin zscale")
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    (pieza.bruto / "E01_T01_H.mp4").unlink()
    _hlg(pieza.bruto / "E01_T01_H.mp4")
    res = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    assert not res.avisos
    for ruta in (res.clips[0].camaras["horizontal"].normalizado,
                 res.clips[0].camaras["horizontal"].proxy):
        v = _sonda(ruta)
        assert v.get("color_transfer") == "bt709" and v.get("color_primaries") == "bt709"


def test_hdr_sin_zscale_avisa(tmp, monkeypatch):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    (pieza.bruto / "E01_T01_H.mp4").unlink()
    _hlg(pieza.bruto / "E01_T01_H.mp4")
    monkeypatch.setattr(modulo, "tiene_zscale", lambda: False)
    res = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    assert any("HDR" in a and "zscale" in a for a in res.avisos)
