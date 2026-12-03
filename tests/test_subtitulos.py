import json
import os
import shutil
import time
from pathlib import Path

import pytest

from estudio.analisis import Palabra
from estudio.config import Marca
from estudio.ffmpeg import ejecutar
from estudio.montaje import Corte, TramoLocucion, VersionMontaje
from estudio.rutas import Pieza
from estudio.subtitulos import (agrupar, cargar_subtitulos, color_ass,
                                escribir_ass, escribir_srt, generar_subtitulos,
                                palabras_timeline)


def P(t, i, f):
    return Palabra(t, i, f, 0.9)


def _an(*palabras):
    return {"palabras": [{"texto": t, "inicio": i, "fin": f, "prob": 0.9}
                         for t, i, f in palabras]}


def test_palabras_timeline_desplaza():
    analisis = {
        "E01_T01": _an(("uno", 0.5, 0.9)),
        "E01_T02": _an(("antes", 0.2, 0.5), ("hola", 1.5, 1.9), ("fuera", 3.2, 3.5)),
    }
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.0, 2.0), Corte("E01_T02", 1.0, 3.0)])
    pal = palabras_timeline(v, analisis)
    assert [(p.texto, round(p.inicio, 3), round(p.fin, 3)) for p in pal] == [
        ("uno", 0.5, 0.9), ("hola", 2.5, 2.9)]


def test_palabras_timeline_audio_false_recorta_y_locucion():
    analisis = {
        "E01_T01": _an(("mudo", 0.5, 0.9), ("borde", 1.8, 2.4)),
        "locucion/vo.wav": _an(("voz", 5.0, 5.4), ("otra", 9.0, 9.5)),
        "E05_T01": _an(("clipvoz", 1.0, 1.5)),
    }
    v = VersionMontaje(
        cortes=[Corte("E01_T01", 0.0, 2.0, audio=False), Corte("E01_T01", 1.0, 2.0)],
        locucion=[TramoLocucion("locucion/vo.wav", 4.0, 6.0, 1.0),
                  TramoLocucion("clip:E05_T01", 0.5, 2.0, 0.0)])
    pal = palabras_timeline(v, analisis)
    # corte 2 empieza en T=2.0: "borde" 1.8-2.4 (punto medio 2.1 fuera) excluida
    assert [(p.texto, round(p.inicio, 3)) for p in pal] == [
        ("clipvoz", 0.5), ("voz", 2.0)]


def test_palabras_timeline_recorta_al_tramo():
    analisis = {"E01_T01": _an(("larga", 0.8, 1.6))}
    v = VersionMontaje(cortes=[Corte("E01_T01", 1.0, 3.0)])
    pal = palabras_timeline(v, analisis)
    assert (pal[0].inicio, pal[0].fin) == pytest.approx((0.0, 0.6))


def test_palabras_timeline_sin_analisis():
    with pytest.raises(KeyError, match="análisis"):
        palabras_timeline(VersionMontaje(cortes=[Corte("E09_T09", 0, 1)]), {})


def test_agrupar_respeta_limites():
    pal = [P("a", 0, .2), P("b", .3, .5), P("c", .6, .8), P("d", .9, 1.1),
           P("e", 2.0, 2.2), P("fffffffffff", 2.3, 2.5), P("ggggggggg", 2.6, 2.8)]
    g = agrupar(pal)
    assert [[p.texto for p in x] for x in g] == [
        ["a", "b", "c"], ["d"], ["e", "fffffffffff"], ["ggggggggg"]]


def test_color_ass():
    assert color_ass("#FFD400") == "&H0000D4FF"
    with pytest.raises(ValueError, match="Color"):
        color_ass("amarillo")


def _marca():
    return Marca()


def test_ass_resaltado(tmp_path):
    g = [[P("hola", 0.5, 0.9), P("mundo", 1.0, 1.4)], [P("fin{x}", 3.0, 3.2)]]
    dest = tmp_path / "s.ass"
    escribir_ass(g, "9x16", _marca(), dest)
    t = dest.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in t and "PlayResY: 1920" in t
    assert ",480,0,0" in t or ",480," in t  # MarginV
    assert "&H0000D4FF" in t
    eventos = [l for l in t.splitlines() if l.startswith("Dialogue:")]
    assert len(eventos) == 3
    assert "HOLA" in eventos[0] and "MUNDO" in eventos[0]
    assert eventos[0].split(",")[1] == "0:00:00.50"
    assert eventos[0].split(",")[2] == "0:00:01.00"   # hasta inicio de la siguiente
    assert eventos[1].split(",")[2] == "0:00:01.65"   # fin + 0.25
    assert eventos[2].split(",")[2] == "0:00:03.45"
    assert r"\{" in eventos[2]
    # estilo: tamaño = round(0.055*1080) = 59
    assert "Style: Estudio,DejaVu Sans,59," in t


def test_ass_fin_limitado_por_siguiente_grupo(tmp_path):
    g = [[P("a", 0.0, 0.5)], [P("b", 0.6, 0.9)]]
    dest = tmp_path / "s.ass"
    escribir_ass(g, "16x9", _marca(), dest)
    ev = [l for l in dest.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue:")]
    assert ev[0].split(",")[2] == "0:00:00.60"


def test_srt_formato(tmp_path):
    pal = [P("hola", 0.5, 0.9), P("a", 1.0, 1.2), P("todos", 1.3, 1.7),
           P("despues", 3.0, 3.5)]
    dest = tmp_path / "s.srt"
    escribir_srt(pal, dest)
    assert dest.read_text(encoding="utf-8") == (
        "1\n00:00:00,500 --> 00:00:01,700\nhola a todos\n\n"
        "2\n00:00:03,000 --> 00:00:03,500\ndespues\n\n")


def test_srt_limite_caracteres(tmp_path):
    pal = [P("x" * 20, 0, .1), P("y" * 20, .2, .3), P("z" * 5, .4, .5)]
    dest = tmp_path / "s.srt"
    escribir_srt(pal, dest)
    t = dest.read_text(encoding="utf-8")
    assert t.count("-->") == 2


def _pieza_con_montaje(tmp_path):
    pieza = Pieza(tmp_path / "Pieza")
    pieza.trabajo.mkdir(parents=True)
    (pieza.trabajo / "montaje.json").write_text("{}", encoding="utf-8")
    return pieza


def test_respeta_subtitulos_editados(tmp_path):
    pieza = _pieza_con_montaje(tmp_path)
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.0, 2.0)])
    analisis = {"E01_T01": _an(("hola", 0.5, 0.9))}
    ruta = generar_subtitulos(pieza, "completa", v, analisis)
    assert ruta == pieza.trabajo / "subtitulos_completa.json"
    assert json.loads(ruta.read_text(encoding="utf-8")) == [
        {"texto": "hola", "inicio": 0.5, "fin": 0.9}]
    ruta.write_text(json.dumps([{"texto": "corregido", "inicio": 0.5, "fin": 0.9}]),
                    encoding="utf-8")
    t = time.time() + 5
    os.utime(ruta, (t, t))
    generar_subtitulos(pieza, "completa", v, analisis)
    pal = cargar_subtitulos(ruta)
    assert pal[0].texto == "corregido" and pal[0].prob == 1.0
    # si montaje.json es más nuevo, se regenera
    os.utime(pieza.trabajo / "montaje.json", (t + 10, t + 10))
    generar_subtitulos(pieza, "completa", v, analisis)
    assert cargar_subtitulos(ruta)[0].texto == "hola"


def test_ass_renderiza_con_libass(tmp_path):
    fuentes = tmp_path / "fuentes"
    fuentes.mkdir()
    ttf = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not ttf.exists():
        pytest.skip("DejaVuSans no disponible")
    shutil.copy(ttf, fuentes / ttf.name)
    d = tmp_path / "carpeta con ñ"
    d.mkdir()
    escribir_ass([[P("hola", 0.2, 0.6), P("mundo", 0.7, 1.2)]], "9x16", _marca(),
                 d / "s.ass")
    ejecutar(["-f", "lavfi", "-i", "color=c=gray:s=270x480:r=30:d=2",
              "-vf", f"ass=s.ass:fontsdir={fuentes.as_posix()}",
              "-frames:v", "30", "salida.mp4"], cwd=d)
    assert (d / "salida.mp4").stat().st_size > 0


def test_ass_sin_mayusculas(tmp_path):
    from dataclasses import replace
    g = [[P("Hola", 0.5, 0.9), P("SolPlus", 1.0, 1.4)]]
    dest = tmp_path / "s.ass"
    escribir_ass(g, "9x16", replace(_marca(), mayusculas=False), dest)
    evento = next(l for l in dest.read_text(encoding="utf-8").splitlines()
                  if l.startswith("Dialogue:"))
    assert "Hola" in evento and "SolPlus" in evento and "HOLA" not in evento


def test_marca_mayusculas(tmp_path):
    import json
    from estudio.config import cargar_marca
    assert Marca().mayusculas is True
    (tmp_path / "marca.json").write_text(json.dumps({"mayusculas": False}), encoding="utf-8")
    assert cargar_marca(tmp_path).mayusculas is False
    (tmp_path / "marca.json").write_text(json.dumps({"mayusculas": "no"}), encoding="utf-8")
    with pytest.raises(ValueError, match="mayusculas"):
        cargar_marca(tmp_path)
