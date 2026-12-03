"""CLI del estudio y prueba de extremo a extremo (sin red ni Whisper)."""
import json
from pathlib import Path

import pytest

from estudio import cli
from estudio.rutas import Pieza
from sinteticos import crear_marca, crear_pieza

PALABRAS = [{"texto": "Texto", "inicio": 0.2, "fin": 0.5},
            {"texto": "de", "inicio": 0.55, "fin": 0.7},
            {"texto": "la", "inicio": 0.75, "fin": 0.9},
            {"texto": "escena", "inicio": 1.0, "fin": 1.4}]


def _repo(tmp: Path, monkeypatch, marca: bool = False) -> Path:
    raiz = tmp / "repo"
    raiz.mkdir()
    proyectos = tmp / "Proyectos"
    proyectos.mkdir()
    (raiz / "config.json").write_text(json.dumps({"proyectos": str(proyectos)}),
                                      encoding="utf-8")
    if marca:
        crear_marca(raiz)
    monkeypatch.setenv("ESTUDIO_RAIZ", str(raiz))
    return proyectos


def test_nueva_pieza(tmp, monkeypatch, capsys):
    proyectos = _repo(tmp, monkeypatch)
    assert cli.main(["nueva-pieza", "Pieza ñandú"]) == 0
    p = proyectos / "Pieza ñandú"
    for d in ("bruto", "locucion", "musica"):
        assert (p / d).is_dir()
    guion = (p / "guion.txt").read_text(encoding="utf-8")
    assert "ESCENA 1" in guion and "ESCENA 2" in guion and "E01_T01_H.mp4" in guion
    notas = (p / "notas.txt").read_text(encoding="utf-8")
    assert "# entregables:" in notas
    # la plantilla no fija entregables (la línea está comentada)
    assert cli.leer_entregables(Pieza(p)) == (None, None)
    assert str(p) in capsys.readouterr().out
    assert cli.main(["nueva-pieza", "Pieza ñandú"]) == 1
    assert "ya existe" in capsys.readouterr().out


def test_estado(tmp, monkeypatch, capsys):
    proyectos = _repo(tmp, monkeypatch)
    crear_pieza(proyectos, escenas=1, tomas=1)   # Proyectos/Pieza
    assert cli.main(["nueva-pieza", "Avena"]) == 0
    capsys.readouterr()
    assert cli.main(["estado"]) == 0
    lineas = capsys.readouterr().out.strip().splitlines()
    assert lineas == ["Avena: sin_material", "Pieza: pendiente"]


def test_pieza_inexistente(tmp, monkeypatch, capsys):
    _repo(tmp, monkeypatch)
    assert cli.main(["validar", "NoExiste"]) == 1
    assert "No existe la pieza" in capsys.readouterr().out


def test_notas_entregables(tmp):
    pieza = Pieza(tmp / "P")
    pieza.raiz.mkdir()
    assert cli.leer_entregables(pieza) == (None, None)
    pieza.notas.write_text("Cliente: Avena\n# entregables: 4x5\n"
                           "Entregables: 9x16, 16x9 | completa, 15s\n", encoding="utf-8")
    assert cli.leer_entregables(pieza) == (["9x16", "16x9"], ["completa", "15s"])
    pieza.notas.write_text("entregables: 9x16\n", encoding="utf-8")
    assert cli.leer_entregables(pieza) == (["9x16"], None)
    pieza.notas.write_text("entregables:  | 30s\n", encoding="utf-8")
    assert cli.leer_entregables(pieza) == (None, ["30s"])
    pieza.notas.write_text("entregables: 1x1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="1x1"):
        cli.leer_entregables(pieza)
    pieza.notas.write_text("entregables: 9x16 | larga\n", encoding="utf-8")
    with pytest.raises(ValueError, match="larga"):
        cli.leer_entregables(pieza)


def test_ayuda_lista_comandos(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for cmd in ("comprobar", "estado", "nueva-pieza", "preparar", "validar", "render",
                "revisar", "cerrar", "reeditar"):
        assert cmd in out


def test_comprobar(tmp, monkeypatch, capsys):
    _repo(tmp, monkeypatch, marca=True)
    codigo = cli.main(["comprobar"])
    out = capsys.readouterr().out
    assert "ffmpeg" in out and "libass" in out and "cortinilla" in out
    assert codigo == 0, out


def test_comprobar_sin_marca(tmp, monkeypatch, capsys):
    _repo(tmp, monkeypatch)
    assert cli.main(["comprobar"]) == 1
    assert "✘" in capsys.readouterr().out


def test_flujo_completo(tmp, monkeypatch, capsys):
    proyectos = _repo(tmp, monkeypatch, marca=True)
    pieza = crear_pieza(proyectos, escenas=2, tomas=1)
    falso = tmp / "transcripcion.json"
    falso.write_text(json.dumps(PALABRAS), encoding="utf-8")
    tf = ["--transcriptor-falso", str(falso)]

    assert cli.main([*tf, "preparar", "Pieza"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "E01_T01" in out and "inventario.json" in out and "guion.json" in out
    assert (pieza.trabajo / "inventario.json").is_file()
    assert (pieza.trabajo / "analisis" / "E01_T01.json").is_file()

    # Sin montaje todavía: validar falla con mensaje claro
    assert cli.main(["validar", "Pieza"]) == 1
    assert "montaje.json" in capsys.readouterr().out

    montaje = {"version": 1, "versiones": {
        "completa": {"cortes": [{"clip": "E01_T01", "entrada": 0.0, "salida": 2.5},
                                {"clip": "E02_T01", "entrada": 0.0, "salida": 2.5}]},
        "30s": {"cortes": [{"clip": "E01_T01", "entrada": 0.0, "salida": 1.6},
                           {"clip": "E02_T01", "entrada": 0.0, "salida": 1.6}]}}}
    (pieza.trabajo / "montaje.json").write_text(json.dumps(montaje), encoding="utf-8")
    assert cli.main(["validar", str(pieza.raiz)]) == 0
    assert "Montaje válido" in capsys.readouterr().out

    assert cli.main(["render", "Pieza"]) == 0, capsys.readouterr().out
    capsys.readouterr()
    ent = pieza.entregables
    assert len(list(ent.glob("*.mp4"))) == 6
    proyectos_ed = list(ent.glob("*.xml")) + list(ent.glob("*.fcpxml"))
    assert len(proyectos_ed) == 8
    assert (ent / "completa.srt").is_file() and (ent / "30s.srt").is_file()

    assert cli.main(["estado"]) == 0
    assert "Pieza: en_curso" in capsys.readouterr().out
    # sin revisión aprobada no se puede cerrar como buena
    assert cli.main(["cerrar", "Pieza", "--ok"]) == 1
    assert "revisar" in capsys.readouterr().out
    assert not (ent / ".aprobado").exists()

    assert cli.main([*tf, "revisar", "Pieza"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "Iteración 1 de 3" in out and "hoja_1.jpg" in out

    assert cli.main(["cerrar", "Pieza", "--ok"]) == 0
    capsys.readouterr()
    assert cli.main(["estado"]) == 0
    assert "Pieza: hecha" in capsys.readouterr().out

    assert cli.main(["reeditar", "Pieza"]) == 0
    assert (pieza.raiz / "entregables_v1" / "completa_9x16.mp4").is_file()
    assert not (pieza.trabajo / "montaje.json").exists()
    assert not (pieza.trabajo / "iteraciones.txt").exists()
    assert not list(pieza.trabajo.glob("subtitulos_*.json"))
    assert (pieza.trabajo / "analisis" / "E01_T01.json").is_file()
    assert (pieza.bruto / "E01_T01_H.mp4").is_file()


@pytest.mark.parametrize("nombre", ["../fuera", "a/b", "a\\b", "C:pieza", "que?", "x*",
                                    "..", "<p>", 'co"mi', "tu|bo", ""])
def test_nueva_pieza_nombre_invalido(tmp, monkeypatch, capsys, nombre):
    proyectos = _repo(tmp, monkeypatch)
    assert cli.main(["nueva-pieza", nombre]) == 1
    assert "no válido" in capsys.readouterr().out
    assert list(proyectos.iterdir()) == []
    assert not (tmp / "fuera").exists()


def test_revisar_sin_entregables_no_gasta_iteracion(tmp, monkeypatch, capsys):
    proyectos = _repo(tmp, monkeypatch)
    pieza = Pieza(proyectos / "P")
    pieza.trabajo.mkdir(parents=True)
    (pieza.trabajo / "guion.json").write_text(
        json.dumps({"archivo": "guion.txt", "escenas": [{"numero": "1", "titulo": "",
                                                          "texto": "Hola"}]}),
        encoding="utf-8")
    (pieza.trabajo / "montaje.json").write_text(json.dumps({"versiones": {"completa": {
        "cortes": [{"clip": "E01_T01", "entrada": 0, "salida": 1}]}}}), encoding="utf-8")
    assert cli.main(["revisar", "P"]) == 2
    assert "No hay entregables" in capsys.readouterr().out
    assert not (pieza.trabajo / "iteraciones.txt").exists()
    assert not (pieza.trabajo / "revision.json").exists()


def test_cerrar_ok_exige_revision_aprobada(tmp, monkeypatch, capsys):
    proyectos = _repo(tmp, monkeypatch)
    pieza = crear_pieza(proyectos, escenas=1, tomas=1)
    pieza.entregables.mkdir()
    (pieza.entregables / "completa_9x16.mp4").write_bytes(b"x")
    assert cli.main(["cerrar", "Pieza", "--ok"]) == 1
    assert "Error:" in capsys.readouterr().out
    pieza.trabajo.mkdir()
    revision = pieza.trabajo / "revision.json"
    revision.write_text(json.dumps({"ok": False, "entregables": {}}), encoding="utf-8")
    assert cli.main(["cerrar", "Pieza", "--ok"]) == 1
    revision.write_text("{roto", encoding="utf-8")
    assert cli.main(["cerrar", "Pieza", "--ok"]) == 1
    revision.write_text(json.dumps({"ok": True, "entregables": {}}), encoding="utf-8")
    assert cli.main(["cerrar", "Pieza", "--ok"]) == 0
    assert "Estado: hecha" in capsys.readouterr().out
    assert (pieza.entregables / ".aprobado").is_file()


@pytest.mark.parametrize("error,frag", [
    (PermissionError(13, "Permission denied", "C:/P/entregables/completa_9x16.mp4"),
     "No se pudo escribir o mover C:/P/entregables/completa_9x16.mp4"),
    (OSError(16, "Device or resource busy", "x.mp4"), "¿está abierto en otro programa?"),
    (KeyError("Falta el análisis de 'E01_T01'."), "Error: Falta el análisis de 'E01_T01'."),
])
def test_errores_de_archivo_en_espanol(tmp, monkeypatch, capsys, error, frag):
    _repo(tmp, monkeypatch)

    def falla(*a):
        raise error
    monkeypatch.setattr(cli, "cmd_estado", falla)
    assert cli.main(["estado"]) == 1
    out = capsys.readouterr().out
    assert frag in out and "Traceback" not in out


def test_aviso_versiones(tmp):
    from estudio.config import Config
    from estudio.montaje import Montaje, VersionMontaje
    pieza = Pieza(tmp / "P")
    pieza.raiz.mkdir()
    cfg = Config(proyectos=tmp)
    m = Montaje(versiones={"completa": VersionMontaje(), "30s": VersionMontaje()})
    assert cli.aviso_versiones(pieza, cfg, m) is None
    m15 = Montaje(versiones={"completa": VersionMontaje()})
    aviso = cli.aviso_versiones(pieza, cfg, m15)
    assert "30s" in aviso and "config.json" in aviso
    pieza.notas.write_text("entregables: 9x16 | completa\n", encoding="utf-8")
    assert cli.aviso_versiones(pieza, cfg, m15) is None
    assert "notas.txt" in cli.aviso_versiones(pieza, cfg, m)
