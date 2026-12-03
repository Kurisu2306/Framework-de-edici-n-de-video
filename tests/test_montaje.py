import json
import subprocess
from pathlib import Path

import pytest

from estudio.inventario import Camara, Clip, Inventario
from estudio.montaje import (Corte, Montaje, MontajeInvalido, TramoLocucion,
                             VersionMontaje, ajustar_a_palabras, cargar_montaje,
                             duracion, guardar_montaje, validar)
from estudio.rutas import Pieza


def _cam(orient, dur):
    return Camara(ruta=Path(f"{orient}.mp4"), ancho=320, alto=180, fps=30.0,
                  duracion=dur, vfr=False, orientacion=orient)


def _inv(dur_ref=3.0, dur_v=3.0, desfase_v=0.0):
    clip = Clip(id="E01_T02", escena="1", toma="2",
                camaras={"horizontal": _cam("horizontal", dur_ref),
                         "vertical": _cam("vertical", dur_v)},
                desfases={"horizontal": 0.0, "vertical": desfase_v},
                referencia="horizontal")
    clip2 = Clip(id="E05_T01", escena="5", toma="1",
                 camaras={"horizontal": _cam("horizontal", 10.0)},
                 desfases={"horizontal": 0.0}, referencia="horizontal")
    return Inventario(clips=[clip, clip2])


def _mont(cortes, locucion=None, musica=None, nombre="completa"):
    return Montaje(versiones={nombre: VersionMontaje(
        cortes=cortes, locucion=locucion or [], musica=musica)})


@pytest.fixture
def pieza(tmp_path):
    p = Pieza(tmp_path / "P")
    for c in (p.locucion, p.musica, p.trabajo):
        c.mkdir(parents=True)
    return p


def test_clip_inexistente(pieza):
    m = _mont([Corte("E09_T01", 0.0, 1.0)])
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("E09_T01" in e for e in errs)


def test_salida_mayor_que_duracion(pieza):
    m = _mont([Corte("E01_T02", 0.0, 3.5)])
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("duración" in e and "E01_T02" in e for e in errs)


def test_entrada_mayor_que_salida(pieza):
    m = _mont([Corte("E01_T02", 2.0, 1.0)])
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("entrada" in e and "salida" in e for e in errs)


def test_camara_secundaria_fuera_de_rango(pieza):
    m = _mont([Corte("E01_T02", 0.0, 3.0)])
    errs = validar(pieza, m, _inv(dur_v=3.0, desfase_v=0.5), {}, 0.0)
    assert any("vertical" in e and "E01_T02" in e for e in errs)


def test_version_excede_duracion(pieza):
    inv = _inv()
    m = _mont([Corte("E05_T01", 0.0, 10.0)] * 6 + [Corte("E05_T01", 0.0, 2.0)])
    assert duracion(m.versiones["completa"]) == 62.0
    errs = validar(pieza, m, inv, {}, 0.0)
    assert any("60" in e and "62" in e for e in errs)


def test_cortinilla_cuenta_en_limite(pieza):
    m = _mont([Corte("E05_T01", 0.0, 10.0)] * 3, nombre="30s")
    assert validar(pieza, m, _inv(), {}, 0.0) == []
    assert any("30" in e for e in validar(pieza, m, _inv(), {}, 1.0))


def test_version_desconocida_y_vacia(pieza):
    m = Montaje(versiones={"rara": VersionMontaje(cortes=[Corte("E05_T01", 0, 1)]),
                           "15s": VersionMontaje(cortes=[])})
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("versión desconocida" in e and "rara" in e for e in errs)
    assert any("15s" in e and "cortes" in e for e in errs)


def test_locucion_fuera_de_timeline(pieza):
    m = _mont([Corte("E01_T02", 0.0, 2.0)],
              [TramoLocucion("clip:E05_T01", 0.0, 2.0, en=1.5)])
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("fuera" in e for e in errs)


def test_locucion_clip_y_archivo(pieza):
    inv = _inv()
    m = _mont([Corte("E01_T02", 0.0, 3.0)],
              [TramoLocucion("clip:E77_T01", 0, 1, 0),
               TramoLocucion("locucion/no.wav", 0, 1, 0),
               TramoLocucion("clip:E05_T01", 0, 11, 0)])
    errs = validar(pieza, m, inv, {}, 0.0)
    assert any("E77_T01" in e for e in errs)
    assert any("locucion/no.wav" in e for e in errs)
    assert any("11" in e and "E05_T01" in e for e in errs)


def test_locucion_archivo_duracion(pieza):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2", str(pieza.locucion / "vo.wav")],
                   check=True)
    ok = _mont([Corte("E01_T02", 0.0, 3.0)], [TramoLocucion("locucion/vo.wav", 0, 2, 0)])
    assert validar(pieza, ok, _inv(), {}, 0.0) == []
    mal = _mont([Corte("E01_T02", 0.0, 3.0)], [TramoLocucion("locucion/vo.wav", 0, 5, 0)])
    assert validar(pieza, mal, _inv(), {}, 0.0)


def test_archivo_musica_no_existe(pieza):
    from estudio.montaje import Musica
    m = _mont([Corte("E01_T02", 0.0, 2.0)], musica=Musica("musica/tema.mp3"))
    errs = validar(pieza, m, _inv(), {}, 0.0)
    assert any("musica/tema.mp3" in e for e in errs)


def test_montaje_valido_sin_errores(pieza):
    from estudio.montaje import Musica
    (pieza.musica / "tema.mp3").write_bytes(b"x")
    m = _mont([Corte("E01_T02", 1.0, 2.5, motivo="x"), Corte("E05_T01", 0, 4)],
              musica=Musica("musica/tema.mp3"))
    assert validar(pieza, m, _inv(), {}, 2.0) == []


def _analisis():
    return {"E01_T02": {"duracion": 3.0, "palabras": [
        {"texto": "hola", "inicio": 1.0, "fin": 1.4, "prob": 0.9}]}}


def test_ajustar_a_palabras():
    m = _mont([Corte("E01_T02", 0.5, 1.2)])
    n = ajustar_a_palabras(m, _analisis())
    c = n.versiones["completa"].cortes[0]
    assert c.salida == pytest.approx(1.48)
    assert c.entrada == pytest.approx(0.5)
    assert m.versiones["completa"].cortes[0].salida == 1.2  # no muta


def test_ajustar_entrada_dentro_de_palabra_y_clamp():
    a = _analisis()
    a["E01_T02"]["palabras"][0]["inicio"] = 0.03
    m = _mont([Corte("E01_T02", 0.2, 2.0), Corte("E01_T02", 0.2, 2.0, audio=False)])
    cs = ajustar_a_palabras(m, a).versiones["completa"].cortes
    assert cs[0].entrada == 0.0  # 0.03-0.08 recortado a 0
    assert cs[1].entrada == 0.2  # audio:false no se toca


def test_ajustar_locucion():
    a = {"locucion/vo.wav": {"duracion": 5.0, "palabras": [
        {"texto": "a", "inicio": 1.0, "fin": 1.4, "prob": 1}]}}
    m = _mont([Corte("E01_T02", 0, 2)], [TramoLocucion("locucion/vo.wav", 0.0, 1.2, 0.0)])
    t = ajustar_a_palabras(m, a).versiones["completa"].locucion[0]
    assert t.salida == pytest.approx(1.48)


def test_ajustar_es_idempotente():
    a = {"E01_T02": {"duracion": 3.0, "palabras": [
        {"texto": "hola", "inicio": 1.0, "fin": 1.4, "prob": 0.9},
        {"texto": "amigos", "inicio": 1.43, "fin": 1.8, "prob": 0.9}]}}
    m = _mont([Corte("E01_T02", 1.5, 2.5), Corte("E01_T02", 0.2, 1.2)])
    una = ajustar_a_palabras(m, a)
    dos = ajustar_a_palabras(una, a)
    c1, c2 = una.versiones["completa"].cortes
    assert c1.entrada == pytest.approx(1.4)   # no entra en "hola" (a 0,03 s)
    assert c2.salida == pytest.approx(1.43)   # no entra en "amigos"
    assert dos == una


def test_json_malformado(pieza):
    (pieza.trabajo / "montaje.json").write_text('{\n "version": 1,\n "versiones": {\n', encoding="utf-8")
    with pytest.raises(MontajeInvalido) as e:
        cargar_montaje(pieza)
    assert "línea 4" in str(e.value) or "línea" in str(e.value)


def test_montaje_inexistente(pieza):
    with pytest.raises(MontajeInvalido, match="No existe montaje.json"):
        cargar_montaje(pieza)


@pytest.mark.parametrize("datos,frag", [
    ({"version": 1}, "versiones"),
    ({"versiones": {"completa": {"cortes": [{"entrada": 0, "salida": 1}]}}}, "completa"),
    ({"versiones": {"completa": {"cortes": [{"clip": "A", "entrada": "x", "salida": 1}]}}},
     "corte 1"),
])
def test_estructura_invalida(pieza, datos, frag):
    (pieza.trabajo / "montaje.json").write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(MontajeInvalido) as e:
        cargar_montaje(pieza)
    assert frag in str(e.value)


def test_cargar_defaults_y_guardar_roundtrip(pieza):
    datos = {"version": 1, "versiones": {"completa": {
        "cortes": [{"clip": "E01_T02", "entrada": 1, "salida": 2}],
        "musica": {"archivo": "musica/t.mp3"}}}}
    (pieza.trabajo / "montaje.json").write_text(json.dumps(datos), encoding="utf-8")
    m = cargar_montaje(pieza)
    v = m.versiones["completa"]
    assert v.cortes[0].audio is True and v.cortes[0].motivo == ""
    assert v.locucion == [] and v.musica.volumen_db == -20
    guardar_montaje(pieza, m)
    m2 = cargar_montaje(pieza)
    assert m2 == m


@pytest.mark.parametrize("datos,frag", [
    ({"versiones": {"completa": {"cortes": [], "locucion": {"archivo": "locucion/vo.wav"}}}},
     "«locucion» debe ser una lista"),
    ({"versiones": {"completa": {"cortes": [
        {"clip": "A", "entrada": 0, "salida": 1, "audio": "false"}]}}}, "«audio»"),
    ({"versiones": {"completa": {"cortes": [
        {"clip": "A", "entrada": 0, "salida": 1, "audio": 0}]}}}, "true o false"),
    ({"version": "dos", "versiones": {"completa": {"cortes": []}}}, "«version»"),
    ({"version": True, "versiones": {"completa": {"cortes": []}}}, "«version»"),
    ({"version": 1, "versiones": {"completa": {"cortes": [], "musica": "musica/a.mp3"}}},
     "musica"),
])
def test_tipos_invalidos(pieza, datos, frag):
    (pieza.trabajo / "montaje.json").write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(MontajeInvalido) as e:
        cargar_montaje(pieza)
    assert frag in str(e.value)


def test_audio_bool_y_version_numerica_valen(pieza):
    datos = {"version": 2.0, "versiones": {"completa": {"locucion": None, "cortes": [
        {"clip": "A", "entrada": 0, "salida": 1, "audio": False}]}}}
    (pieza.trabajo / "montaje.json").write_text(json.dumps(datos), encoding="utf-8")
    m = cargar_montaje(pieza)
    assert m.version == 2 and m.versiones["completa"].cortes[0].audio is False
