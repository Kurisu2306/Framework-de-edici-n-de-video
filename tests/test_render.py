"""Render de entregables (pieza sintética, sin red)."""
import json
import os
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from estudio.config import Config, cargar_marca
from estudio.ffmpeg import ejecutar, sondear
from estudio.inventario import crear_inventario
from estudio.montaje import Corte, Montaje, Musica, TramoLocucion, VersionMontaje
from estudio.normalizar import fps_salida, normalizar
from estudio.montaje import guardar_montaje
from estudio.render import (FORMATOS, camara_para, frames_cortes, render_entregable,
                            render_todo)
from estudio.rutas import Pieza, RutaProtegida
from estudio.sincronizar import sincronizar
from sinteticos import crear_marca, crear_pieza, crear_toma

DESFASE = 0.42
SUBS = [{"texto": "hola", "inicio": 0.2, "fin": 0.6},
        {"texto": "mundo", "inicio": 0.7, "fin": 1.1},
        {"texto": "adiós", "inicio": 2.2, "fin": 2.6}]


def _preparar(pieza: Pieza, tmp: Path):
    inv = crear_inventario(pieza, Config(proyectos=tmp))
    inv = sincronizar(normalizar(pieza, inv))
    pieza.trabajo.mkdir(parents=True, exist_ok=True)
    (pieza.trabajo / "subtitulos_completa.json").write_text(
        json.dumps(SUBS, ensure_ascii=False), encoding="utf-8")
    return inv


def _montaje_simple(audio2=True, **kw) -> Montaje:
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.5, 2.0),
                               Corte("E02_T01", 0.3, 1.8, audio=audio2)], **kw)
    return Montaje(versiones={"completa": v})


def _foto(pieza: Pieza) -> dict:
    out = {}
    for carpeta in (pieza.bruto, pieza.locucion, pieza.musica):
        for f in sorted(carpeta.rglob("*")):
            out[str(f)] = (f.stat().st_size, f.stat().st_mtime_ns)
    return out


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("render")
    pieza = crear_pieza(tmp, escenas=2, tomas=1)
    # La vertical de E02_T01 empieza 0.42 s más tarde que la horizontal (referencia).
    crear_toma(pieza.bruto / "E02_T01_V.mp4", 180, 320, 3.0,
               patron_audio_semilla=2, desfase=DESFASE)
    ejecutar(["-f", "lavfi", "-i", "sine=frequency=330:duration=2", "-ar", "48000",
              str(pieza.musica / "fondo.wav")])
    ejecutar(["-f", "lavfi", "-i", "sine=frequency=550:duration=2", "-ar", "48000",
              str(pieza.locucion / "vo.wav")])
    inv = _preparar(pieza, tmp)
    montaje = _montaje_simple(
        locucion=[TramoLocucion("locucion/vo.wav", 0.0, 1.0, 0.5),
                  TramoLocucion("clip:E01_T01", 2.0, 2.5, 2.0)],
        musica=Musica("musica/fondo.wav", -20))
    marca = cargar_marca(crear_marca(tmp))
    antes = _foto(pieza)
    salida = render_entregable(pieza, inv, montaje, "completa", "9x16", marca,
                               fps_salida(inv), pieza.entregables / "completa_9x16.mp4")
    return {"tmp": tmp, "pieza": pieza, "inv": inv, "montaje": montaje, "marca": marca,
            "antes": antes, "salida": salida}


def _video(info):
    return next(s for s in info["streams"] if s["codec_type"] == "video")


def _audio(info):
    return [s for s in info["streams"] if s["codec_type"] == "audio"]


def test_render_9x16(base):
    salida = base["salida"]
    assert salida == (base["pieza"].entregables / "completa_9x16.mp4").resolve()
    info = sondear(salida)
    v = _video(info)
    assert (v["width"], v["height"]) == (1080, 1920)
    assert v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p"
    assert v["r_frame_rate"] == "30/1"
    a = _audio(info)
    assert a and a[0]["codec_name"] == "aac" and a[0]["sample_rate"] == "48000"
    # 1.5 + 1.5 s de cortes + 1 s de cortinilla
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.1)


def test_render_16x9_usa_horizontal(base):
    clip = next(c for c in base["inv"].clips if c.id == "E01_T01")
    cam, modo = camara_para(clip, "16x9")
    assert cam is clip.camaras["horizontal"] and modo == "directo"
    assert camara_para(clip, "9x16") == (clip.camaras["vertical"], "directo")
    assert camara_para(clip, "4x5") == (clip.camaras["vertical"], "directo")
    assert FORMATOS["16x9"] == (1920, 1080, "horizontal")

    pieza = base["pieza"]
    copia = base["tmp"] / "copia_9x16.mp4"
    shutil.copyfile(base["salida"], copia)
    rutas = render_todo(pieza, base["inv"], base["montaje"], Config(proyectos=base["tmp"]),
                        base["marca"], pieza.entregables, formatos=["16x9"])
    # el 9x16 ya no se pide: render_todo lo retira (se restaura para las demás pruebas)
    assert not base["salida"].exists()
    shutil.move(str(copia), str(base["salida"]))
    mp4 = (pieza.entregables / "completa_16x9.mp4").resolve()
    srt = (pieza.entregables / "completa.srt").resolve()
    assert set(rutas) == {mp4, srt}
    v = _video(sondear(mp4))
    assert (v["width"], v["height"]) == (1920, 1080)
    assert "hola mundo" in srt.read_text(encoding="utf-8")


def test_render_reencuadre_desde_vertical(tmp, base):
    pieza = crear_pieza(tmp, camaras=("vertical",), escenas=2, tomas=1)
    inv = _preparar(pieza, tmp)
    clip = inv.clips[0]
    cam, modo = camara_para(clip, "16x9")
    assert cam is clip.camaras["vertical"] and modo == "recorte"
    salida = render_entregable(pieza, inv, _montaje_simple(audio2=False), "completa", "16x9",
                               base["marca"], fps_salida(inv),
                               pieza.entregables / "completa_16x9.mp4")
    info = sondear(salida)
    v = _video(info)
    assert (v["width"], v["height"]) == (1920, 1080)
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.1)


def test_render_ruta_con_espacios_y_acentos(tmp):
    provisional = crear_pieza(tmp / "prov", camaras=("horizontal",), escenas=2, tomas=1)
    raiz = tmp / "Pieza ñandú 1"
    shutil.move(str(provisional.raiz), str(raiz))
    pieza = Pieza(raiz)
    inv = _preparar(pieza, tmp)
    dir_marca = crear_marca(tmp / "prov")
    marca_dir = tmp / "Marca ñ é"
    shutil.move(str(dir_marca), str(marca_dir))
    # Cortinilla sin pista de audio: se rellena con silencio.
    ejecutar(["-f", "lavfi", "-i", "color=c=blue:s=180x320:r=30:d=1", "-c:v", "libx264",
              "-pix_fmt", "yuv420p", str(marca_dir / "cortinilla_vertical.mp4")])
    marca = cargar_marca(marca_dir)
    salida = render_entregable(pieza, inv, _montaje_simple(), "completa", "4x5", marca,
                               fps_salida(inv), pieza.entregables / "completa_4x5.mp4")
    assert "ñandú" in str(salida)
    info = sondear(salida)
    v = _video(info)
    assert (v["width"], v["height"]) == (1080, 1350)
    assert _audio(info)
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.1)


def test_render_loudness(base):
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(base["salida"]),
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    resumen = r.stderr[r.stderr.rfind("Summary:"):]
    integrado = float(re.search(r"I:\s+(-?[\d.]+) LUFS", resumen).group(1))
    pico = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", resumen).group(1))
    assert integrado == pytest.approx(-14.0, abs=1.0)
    assert pico <= -0.5


def _frames_gris(ruta: Path, vf_extra: str, ancho=90, alto=80) -> np.ndarray:
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(ruta),
         "-vf", f"{vf_extra}crop=iw:ih*0.45:0:ih*0.2,scale={ancho}:{alto},format=gray",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True)
    assert r.returncode == 0, r.stderr
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, alto, ancho).astype(np.float32)


def test_render_desfase_aplicado(base):
    clip = next(c for c in base["inv"].clips if c.id == "E02_T01")
    desfase = clip.desfases["vertical"]
    assert desfase == pytest.approx(DESFASE, abs=0.02)
    # El segundo corte (E02_T01 0.3–1.8) empieza en el frame 45 (1.5 s a 30 fps).
    render = _frames_gris(base["salida"], "select=eq(n\\,45),")
    assert len(render) == 1
    fuente = _frames_gris(clip.camaras["vertical"].normalizado, "")
    difs = np.abs(fuente - render[0]).mean(axis=(1, 2))
    esperado = round((0.3 + desfase) * 30)
    assert abs(int(np.argmin(difs)) - esperado) <= 1
    # Sin aplicar el desfase el frame sería muy distinto.
    assert difs[round(0.3 * 30)] > 3 * difs.min() + 1


def test_render_no_escribe_en_bruto(base):
    pieza = base["pieza"]
    assert _foto(pieza) == base["antes"]
    with pytest.raises(RutaProtegida):
        render_entregable(pieza, base["inv"], base["montaje"], "completa", "9x16",
                          base["marca"], 30, pieza.bruto / "malo.mp4")
    assert not (pieza.bruto / "malo.mp4").exists()


def test_render_errores_claros(base):
    pieza, inv = base["pieza"], base["inv"]
    destino = pieza.entregables / "x.mp4"
    with pytest.raises(ValueError, match="logo"):
        render_entregable(pieza, inv, base["montaje"], "completa", "9x16",
                          replace(base["marca"], logo=None), 30, destino)
    with pytest.raises(ValueError, match="cortinilla"):
        render_entregable(pieza, inv, base["montaje"], "completa", "4x5",
                          replace(base["marca"], cortinillas={}), 30, destino)
    with pytest.raises(ValueError, match="[Ff]ormato"):
        render_entregable(pieza, inv, base["montaje"], "completa", "1x1",
                          base["marca"], 30, destino)
    sin_norm = Montaje(versiones=base["montaje"].versiones)
    inv2 = type(inv)(clips=[replace(c, camaras={k: replace(v, normalizado=None)
                                                for k, v in c.camaras.items()})
                            for c in inv.clips])
    with pytest.raises(ValueError, match="normaliza"):
        render_entregable(pieza, inv2, sin_norm, "completa", "9x16", base["marca"], 30, destino)
    assert not destino.exists()


def test_frames_cortes_sin_deriva():
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.0, 0.517) for _ in range(20)])
    frames = frames_cortes(v, 30)
    assert sum(frames) == round(20 * 0.517 * 30)
    t = 0.0
    for i, n in enumerate(frames):
        t += 0.517
        assert abs(sum(frames[:i + 1]) / 30 - t) <= 0.5 / 30 + 1e-9
    with pytest.raises(ValueError, match="menos de un frame"):
        frames_cortes(VersionMontaje(cortes=[Corte("E01_T01", 0.0, 0.01)]), 30)


def test_render_tramo_fuera_de_camara(base):
    # E02_T01 vertical va +0.42 s: 2.0–2.9 en referencia es 2.42–3.32 en la vertical (dura 3 s).
    m = Montaje(versiones={"completa": VersionMontaje(cortes=[Corte("E02_T01", 2.0, 2.9)])})
    destino = base["pieza"].entregables / "fuera.mp4"
    with pytest.raises(ValueError, match=r"fuera de la cámara vertical del clip E02_T01"):
        render_entregable(base["pieza"], base["inv"], m, "completa", "9x16",
                          base["marca"], 30, destino)
    assert not destino.exists()


def test_render_regenera_subtitulos_si_montaje_cambia(base):
    pieza = base["pieza"]
    ruta_subs = pieza.trabajo / "subtitulos_30s.json"
    analisis = pieza.trabajo / "analisis"
    montaje = Montaje(versiones={"30s": _montaje_simple().versiones["completa"]})
    try:
        ruta_subs.write_text(json.dumps([{"texto": "viejo", "inicio": 0.1, "fin": 0.5}]),
                             encoding="utf-8")
        analisis.mkdir(parents=True, exist_ok=True)
        for cid in ("E01_T01", "E02_T01"):
            (analisis / f"{cid}.json").write_text(json.dumps(
                {"id": cid, "palabras": [{"texto": "nuevo", "inicio": 1.0, "fin": 1.4,
                                          "prob": 0.9}]}), encoding="utf-8")
        ruta_m = guardar_montaje(pieza, montaje)
        st = ruta_subs.stat()
        os.utime(ruta_m, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        render_entregable(pieza, base["inv"], montaje, "30s", "9x16", base["marca"], 30,
                          pieza.entregables / "30s_9x16.mp4")
        textos = [w["texto"] for w in json.loads(ruta_subs.read_text(encoding="utf-8"))]
        assert textos == ["nuevo", "nuevo"]
        assert "NUEVO" in (pieza.trabajo / "render" / "30s_9x16" / "subs.ass").read_text(
            encoding="utf-8")
    finally:
        (pieza.trabajo / "montaje.json").unlink(missing_ok=True)
        shutil.rmtree(analisis, ignore_errors=True)


def test_render_sonoridad_corregida_como_revision(base, tmp):
    """Cortes de 2.5 s: loudnorm sola quedaba en -15.2 LUFS medido con ebur128."""
    from estudio.revision import _medir_audio
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.0, 2.5), Corte("E02_T01", 0.0, 2.5)])
    pieza = base["pieza"]
    salida = render_entregable(pieza, base["inv"], Montaje(versiones={"completa": v}),
                               "completa", "4x5", base["marca"], fps_salida(base["inv"]),
                               pieza.entregables / "sonoridad_4x5.mp4")
    integrado, pico = _medir_audio(salida)
    assert integrado == pytest.approx(-14.0, abs=0.5)
    assert pico <= -1.0
    assert not list(pieza.entregables.glob("*.parcial*")) and not list(
        pieza.entregables.glob("*.sonoridad*"))


def test_corregir_sonoridad_con_limitador(tmp):
    """Material muy picudo y bajo (-17 LUFS, pico -0,4): ganancia + limitador → -14/-1."""
    from estudio.render_audio import corregir_sonoridad, medir_ebur128
    ruta = tmp / "picudo.mp4"
    ejecutar(["-f", "lavfi", "-i", "color=c=black:s=64x64:r=25:d=6", "-f", "lavfi", "-i",
              "aevalsrc='0.9*sin(2*PI*440*t)*lt(mod(t,1),0.05)+0.08*sin(2*PI*220*t)'"
              ":s=48000:d=6", "-c:v", "libx264", "-c:a", "aac", "-b:a", "192k",
              "-shortest", str(ruta)])
    i0, p0 = medir_ebur128(ruta)
    assert i0 < -16 and p0 > -1.0
    i, pico = corregir_sonoridad(ruta, tmp / "temporal.mp4")
    assert i == pytest.approx(-14.0, abs=0.5) and pico <= -1.0
    assert (i, pico) == medir_ebur128(ruta)
    assert not (tmp / "temporal.mp4").exists()
    assert any(s["codec_type"] == "video" for s in sondear(ruta)["streams"])


def _volumen_medio(ruta: Path, hasta: float) -> float:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-t", f"{hasta}", "-i", str(ruta),
                        "-vn", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return float(re.search(r"mean_volume:\s*(-?[\d.]+|-inf) dB", r.stderr).group(1)
                 .replace("-inf", "-200"))


def test_render_audio_de_dialogo_desde_camara_de_referencia(tmp, base):
    """La vertical (9x16) graba solo silencio: el diálogo sale de la horizontal."""
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    vertical = pieza.bruto / "E01_T01_V.mp4"
    muda = tmp / "muda.mp4"
    ejecutar(["-i", vertical, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
              "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", muda])
    shutil.move(str(muda), str(vertical))
    inv = normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp)))
    assert inv.clips[0].referencia == "horizontal"
    pieza.trabajo.mkdir(parents=True, exist_ok=True)
    (pieza.trabajo / "subtitulos_completa.json").write_text("[]", encoding="utf-8")
    m = Montaje(versiones={"completa": VersionMontaje(cortes=[Corte("E01_T01", 0.0, 2.5)])})
    salida = render_entregable(pieza, inv, m, "completa", "9x16", base["marca"],
                               fps_salida(inv), pieza.entregables / "completa_9x16.mp4")
    assert _volumen_medio(salida, 2.4) > -40


def test_posicion_logo_respeta_zonas_seguras():
    from estudio.config import Marca
    from estudio.render import posicion_logo
    marca = Marca()
    # 9x16: la barra superior de TikTok/Reels ocupa el 10 % (192 px) > margen (43 px)
    assert posicion_logo(marca, "9x16") == ("main_w-overlay_w-43", "192")
    marca.logo_posicion = "abajo_izquierda"
    # abajo: por encima de la franja segura (480) y de la línea de subtítulos (95) + margen
    assert posicion_logo(marca, "9x16") == ("43", "main_h-overlay_h-618")
    marca.logo_posicion = "arriba_izquierda"
    marca.zonas_seguras["16x9"]["arriba"] = 0.0
    assert posicion_logo(marca, "16x9") == ("77", "77")    # margen 0.04 × 1920
    marca.logo_posicion = "centro"
    with pytest.raises(ValueError, match="logo_posicion"):
        posicion_logo(marca, "9x16")


def test_render_todo_borra_entregables_obsoletos(tmp, base, monkeypatch):
    import estudio.render as modulo
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    ent = pieza.entregables
    ent.mkdir(parents=True)
    (ent / "REVISAR").mkdir()
    viejos = ["15s_9x16.mp4", "completa_16x9.mp4", "15s.srt", "15s_premiere_vertical.xml",
              "15s_resolve_horizontal.fcpxml", ".aprobado"]
    conservar = ["completa_9x16.mp4", "completa.srt", "completa_premiere_vertical.xml",
                 "notas del cliente.txt", "REVISAR"]
    for n in viejos + conservar[:-1]:
        (ent / n).write_text("x", encoding="utf-8")
    (ent / "REVISAR" / "15s_9x16.mp4").write_text("x", encoding="utf-8")
    llamadas = []
    monkeypatch.setattr(modulo, "render_entregable",
                        lambda *a, **k: llamadas.append(a[4]) or a[-1])
    monkeypatch.setattr(modulo, "_palabras_version", lambda *a: [])
    m = Montaje(versiones={"completa": VersionMontaje(cortes=[Corte("E01_T01", 0, 1)])})
    from estudio.inventario import Inventario
    modulo.render_todo(pieza, Inventario(), m, Config(proyectos=tmp), base["marca"], ent,
                       formatos=["9x16"])
    assert llamadas == ["9x16"]
    assert sorted(p.name for p in ent.iterdir()) == sorted(conservar)
    assert (ent / "REVISAR" / "15s_9x16.mp4").is_file()
