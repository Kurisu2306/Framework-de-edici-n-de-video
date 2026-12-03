import pytest

from estudio.config import cargar_config, cargar_marca
from estudio.ffmpeg import sondear
from estudio.rutas import Pieza, RutaProtegida, ruta_escribible
from sinteticos import crear_marca, crear_pieza, crear_toma


@pytest.fixture
def p(tmp_path):
    return crear_pieza(tmp_path, escenas=1, tomas=1)


def test_ruta_escribible_rechaza_bruto(p):
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.bruto / "x.mp4")
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.locucion / "x.wav")
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.musica / "x.mp3")
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.raiz / "../fuera.txt")
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.bruto / ".." / "bruto" / "x.mp4")
    with pytest.raises(RutaProtegida):
        ruta_escribible(p, p.guion())


def test_ruta_escribible_acepta_trabajo(p):
    r = ruta_escribible(p, p.trabajo / "a" / "b.json")
    assert p.trabajo.resolve() in r.parents


def test_cargar_config_por_defecto(tmp_path):
    c = cargar_config(tmp_path)
    assert c.formatos == ["9x16", "4x5", "16x9"]
    assert c.versiones == ["completa", "30s"]
    assert c.whisper_modelo == "small"
    assert c.whisper_dispositivo == "cpu"
    assert len(c.patrones_nombre) == 2


def test_cargar_config_json(tmp_path):
    (tmp_path / "config.json").write_text(
        '{"formatos":["9x16"],"whisper":{"modelo":"base"}}', encoding="utf-8")
    c = cargar_config(tmp_path)
    assert c.formatos == ["9x16"] and c.whisper_modelo == "base"
    assert c.whisper_dispositivo == "cpu"


def test_cargar_marca(tmp_path):
    m = cargar_marca(crear_marca(tmp_path))
    assert m.logo.exists()
    assert set(m.cortinillas) == {"vertical", "horizontal"}
    assert m.fuente is not None and m.fuente.exists()
    assert m.zonas_seguras["9x16"]["abajo"] == 0.25
    assert m.zonas_seguras["4x5"]["abajo"] == 0.15
    assert m.zonas_seguras["16x9"]["abajo"] == 0.10


def test_sintetico_tiene_audio_y_video(tmp_path):
    r = crear_toma(tmp_path / "t.mp4", 1920, 1080, 1.0)
    tipos = {s["codec_type"]: s for s in sondear(r)["streams"]}
    assert tipos["video"]["width"] == 1920 and tipos["video"]["height"] == 1080
    assert "audio" in tipos


def test_sintetico_vfr(tmp_path):
    r = crear_toma(tmp_path / "v.mp4", 320, 180, 3.0, vfr=True)
    v = next(s for s in sondear(r)["streams"] if s["codec_type"] == "video")
    assert v["r_frame_rate"] != v["avg_frame_rate"]


def test_crear_pieza_estructura(tmp_path):
    p = crear_pieza(tmp_path)
    assert sorted(f.name for f in p.bruto.iterdir()) == [
        f"E0{e}_T0{t}_{c}.mp4" for e in (1, 2) for t in (1, 2) for c in "HV"]
    assert "ESCENA 2" in p.guion().read_text(encoding="utf-8")
