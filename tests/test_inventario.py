import shutil

from estudio.config import Config
from estudio.inventario import (Camara, Inventario, crear_inventario,
                                estado_pieza, parsear_nombre)
from estudio.config import PATRONES_NOMBRE
from estudio.rutas import Pieza
from sinteticos import crear_pieza, crear_toma


def cfg(tmp):
    return Config(proyectos=tmp)


def test_parsear_nombre():
    assert parsear_nombre("E03_T02_H.mp4", PATRONES_NOMBRE) == ("3", "2")
    assert parsear_nombre("Escena 12 toma 1.MOV", PATRONES_NOMBRE) == ("12", "1")
    assert parsear_nombre("sc1-tk4.mp4", PATRONES_NOMBRE) == ("1", "4")
    assert parsear_nombre("IMG_2201.mp4", PATRONES_NOMBRE) is None


def test_inventario_dos_camaras(tmp):
    pieza = crear_pieza(tmp)
    inv = crear_inventario(pieza, cfg(tmp))
    assert len(inv.clips) == 4
    assert [c.id for c in inv.clips] == ["E01_T01", "E01_T02", "E02_T01", "E02_T02"]
    for c in inv.clips:
        assert set(c.camaras) == {"horizontal", "vertical"}
        assert c.referencia == "horizontal"
        assert c.desfases == {"horizontal": 0.0, "vertical": 0.0}
        assert c.camaras["vertical"].alto > c.camaras["vertical"].ancho
        assert not c.camaras["horizontal"].vfr
    assert inv.avisos == []


def test_inventario_una_camara(tmp):
    pieza = crear_pieza(tmp, camaras=("vertical",))
    inv = crear_inventario(pieza, cfg(tmp))
    assert len(inv.clips) == 4
    assert all(c.referencia == "vertical" for c in inv.clips)
    assert inv.avisos == []


def test_inventario_no_clasificados(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    crear_toma(pieza.bruto / "IMG_2201.mp4", 320, 180, 1.0)
    inv = crear_inventario(pieza, cfg(tmp))
    assert [p.name for p in inv.sin_clasificar] == ["IMG_2201.mp4"]
    assert any("IMG_2201.mp4" in a for a in inv.avisos)


def test_inventario_duplicado(tmp):
    pieza = crear_pieza(tmp, camaras=("horizontal",), escenas=1, tomas=1)
    largo = pieza.bruto / "E01_T01_H_otra.mp4"
    crear_toma(largo, 320, 180, 5.0)
    inv = crear_inventario(pieza, cfg(tmp))
    assert len(inv.clips) == 1
    assert inv.clips[0].camaras["horizontal"].ruta == largo
    aviso = " ".join(inv.avisos)
    assert "E01_T01_H.mp4" in aviso and "E01_T01_H_otra.mp4" in aviso


def test_vfr_detectado(tmp):
    pieza = Pieza(tmp / "P")
    pieza.bruto.mkdir(parents=True)
    crear_toma(pieza.bruto / "E01_T01.mp4", 320, 180, 2.0, vfr=True)
    inv = crear_inventario(pieza, cfg(tmp))
    assert inv.clips[0].camaras["horizontal"].vfr


def test_audio_en_bruto_y_listas(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1, camaras=("horizontal",))
    shutil.copy(pieza.bruto / "E01_T01_H.mp4", pieza.bruto / "nota.mp4")  # no clasif.
    (pieza.bruto / "voz.wav").write_bytes(b"x")
    (pieza.locucion / "loc.wav").write_bytes(b"x")
    (pieza.musica / "m.mp3").write_bytes(b"x")
    inv = crear_inventario(pieza, cfg(tmp))
    assert [p.name for p in inv.locuciones] == ["loc.wav"]
    assert [p.name for p in inv.musica] == ["m.mp3"]
    assert "voz.wav" in [p.name for p in inv.sin_clasificar]
    assert any("voz.wav" in a for a in inv.avisos)


def test_json_ida_y_vuelta(tmp):
    pieza = crear_pieza(tmp, escenas=1, tomas=1)
    inv = crear_inventario(pieza, cfg(tmp))
    inv.clips[0].camaras["vertical"].normalizado = tmp / "n.mp4"
    inv.sin_clasificar.append(tmp / "x.mp4")
    ruta = tmp / "inv.json"
    inv.guardar(ruta)
    otro = Inventario.cargar(ruta)
    assert otro == inv
    assert isinstance(otro.clips[0].camaras["horizontal"], Camara)
    assert otro.clips[0].camaras["horizontal"].proxy is None
    assert otro.clips[0].camaras["vertical"].normalizado == tmp / "n.mp4"


def test_estado_pieza(tmp):
    pieza = Pieza(tmp / "P")
    pieza.raiz.mkdir()
    assert estado_pieza(pieza) == "sin_material"
    pieza.bruto.mkdir()
    assert estado_pieza(pieza) == "sin_material"
    (pieza.bruto / "E01_T01.mp4").write_bytes(b"x")
    assert estado_pieza(pieza) == "sin_guion"
    (pieza.raiz / "guion.txt").write_text("hola", encoding="utf-8")
    assert estado_pieza(pieza) == "pendiente"
    pieza.entregables.mkdir()
    assert estado_pieza(pieza) == "pendiente"
    (pieza.entregables / "completa_9x16.mp4").write_bytes(b"x")
    assert estado_pieza(pieza) == "en_curso"      # renderizada, sin aprobar
    (pieza.entregables / ".aprobado").write_text("ok", encoding="utf-8")
    assert estado_pieza(pieza) == "hecha"
    pieza.revisar.mkdir()
    assert estado_pieza(pieza) == "revisar"


def test_rotacion_movil_intercambia_ancho_alto(tmp):
    from estudio.ffmpeg import ejecutar
    pieza = Pieza(tmp / "P")
    pieza.bruto.mkdir(parents=True)
    base = crear_toma(tmp / "base.mp4", 320, 180, 1.0)
    ejecutar(["-display_rotation", "90", "-i", base, "-c", "copy",
              pieza.bruto / "E01_T01.mp4"])
    cam = crear_inventario(pieza, cfg(tmp)).clips[0].camaras
    assert set(cam) == {"vertical"}
    assert (cam["vertical"].ancho, cam["vertical"].alto) == (180, 320)
