"""Espacio de trabajo de Claude: settings, skills, config, marca, lanzadores y documentación."""
import argparse
import json
import re
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from estudio import cli
from estudio.config import Config, Marca, cargar_config, cargar_marca

RAIZ = Path(__file__).resolve().parents[1]
SKILLS = ("editar-todo", "editar-pieza", "criterios-montaje", "revisar-final", "nueva-pieza")
RE_COMANDO = re.compile(r"(?:\./estudio|estudio\.cmd)\s+([a-z][a-z-]*)")


def _subcomandos() -> set[str]:
    parser = cli.crear_parser()
    for accion in parser._actions:
        if isinstance(accion, argparse._SubParsersAction):
            return set(accion.choices)
    raise AssertionError("cli.crear_parser() no tiene subcomandos")


def _documentos() -> list[Path]:
    return [RAIZ / "CLAUDE.md", RAIZ / "README.md",
            *(RAIZ / ".claude" / "skills" / s / "SKILL.md" for s in SKILLS)]


def test_settings_json_valido():
    datos = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))
    permitir = datos["permissions"]["allow"]
    denegar = datos["permissions"]["deny"]
    for regla in ("Bash(./estudio:*)", "Bash(./estudio.cmd:*)",
                  "Bash(.venv/Scripts/python.exe -m estudio:*)", "PowerShell(.\\estudio.cmd:*)",
                  "Read", "Edit(Proyectos/**/_trabajo/**)", "Write(Proyectos/**/_trabajo/**)",
                  "Write(Proyectos/**/INFORME.md)"):
        assert regla in permitir, regla
    for carpeta in ("bruto", "locucion", "musica"):
        assert f"Edit(Proyectos/**/{carpeta}/**)" in denegar
        assert f"Write(Proyectos/**/{carpeta}/**)" in denegar
    assert "Bash(git push:*)" in denegar
    assert not set(permitir) & set(denegar)


def test_skills_tienen_frontmatter():
    for nombre in SKILLS:
        texto = (RAIZ / ".claude" / "skills" / nombre / "SKILL.md").read_text(encoding="utf-8")
        assert texto.startswith("---\n"), nombre
        cabecera = texto.split("---", 2)[1]
        assert re.search(rf"(?m)^name:\s*{re.escape(nombre)}\s*$", cabecera), nombre
        m = re.search(r"(?m)^description:\s*(.+)$", cabecera)
        assert m and len(m.group(1)) > 40, nombre


def test_config_json_coincide_con_defaults():
    assert cargar_config(RAIZ) == Config(proyectos=RAIZ / "Proyectos")
    datos = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    assert set(datos) == {"proyectos", "formatos", "versiones", "whisper", "patrones_nombre"}


def test_marca_json_carga():
    datos = json.loads((RAIZ / "Marca" / "marca.json").read_text(encoding="utf-8"))
    assert datos["logo"] == "logo.png"
    marca = asdict(cargar_marca(RAIZ / "Marca"))
    defecto = asdict(Marca())
    for clave in ("logo", "cortinillas", "fuente"):   # archivos locales del equipo
        marca.pop(clave)
        defecto.pop(clave)
    assert marca == defecto
    assert (RAIZ / "Marca" / "README.md").is_file()


def test_comandos_documentados_existen():
    validos = _subcomandos()
    citados: set[str] = set()
    for doc in _documentos():
        for cmd in RE_COMANDO.findall(doc.read_text(encoding="utf-8")):
            assert cmd in validos, f"{doc.name}: «{cmd}» no es un subcomando de estudio"
            citados.add(cmd)
    # el flujo completo está documentado
    assert {"preparar", "validar", "render", "revisar", "cerrar", "reeditar", "estado",
            "nueva-pieza", "comprobar"} <= citados


def test_claude_md_reglas_y_flujo():
    texto = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    for clave in ("bruto", "INFORME.md", "montaje.json", "motivo", "notas.txt",
                  "subtitulos_", "Iteración", "instalar.cmd", "GitHub"):
        assert clave in texto, clave
    orden = [texto.index(f"./estudio {c}") for c in
             ("preparar", "validar", "render", "revisar", "cerrar")]
    assert orden == sorted(orden)


def test_lanzador_cmd():
    texto = (RAIZ / "estudio.cmd").read_text(encoding="ascii")
    assert '"%~dp0.venv\\Scripts\\python.exe" -m estudio %*' in texto


@pytest.mark.skipif(shutil.which("bash") is None, reason="sin bash")
def test_lanzador_bash_ejecuta_la_cli():
    lanzador = RAIZ / "estudio"
    assert lanzador.read_bytes().startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in lanzador.read_bytes()
    r = subprocess.run(["bash", str(lanzador), "--help"], cwd=RAIZ, capture_output=True,
                       text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "nueva-pieza" in r.stdout


def test_lanzador_bash_ejecutable_en_git():
    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        pytest.skip("sin git")
    r = subprocess.run(["git", "ls-files", "-s", "estudio"], cwd=RAIZ, capture_output=True,
                       text=True)
    assert r.stdout.startswith("100755"), r.stdout


def test_finales_de_linea_fijados():
    attrs = (RAIZ / ".gitattributes").read_text(encoding="utf-8")
    assert re.search(r"(?m)^estudio\s+.*eol=lf", attrs)
    assert re.search(r"(?m)^\*\.cmd\s+.*eol=crlf", attrs)
    assert re.search(r"(?m)^\*\.ps1\s+.*eol=crlf", attrs)


def test_ps1_con_bom_y_sintaxis_basica():
    # Windows PowerShell 5.1 lee los .ps1 sin BOM como ANSI y rompe los acentos.
    for nombre in ("instalar.ps1", "comprobar.ps1"):
        datos = (RAIZ / nombre).read_bytes()
        assert datos.startswith(b"\xef\xbb\xbf"), nombre
        texto = datos.decode("utf-8-sig")
        assert '$ErrorActionPreference = "Stop"' in texto
        # sin comillas tipográficas: PowerShell las trata como comillas
        assert not set("“”‘’") & set(texto), nombre
        for a, b in ("()", "{}", "[]"):
            assert texto.count(a) == texto.count(b), (nombre, a)
    instalar = (RAIZ / "instalar.ps1").read_text(encoding="utf-8-sig")
    for clave in ("Gyan.FFmpeg", "Python.Python.3.12", "nvidia-smi", "nvidia-cublas-cu12",
                  "nvidia-cudnn-cu12", "UTF8Encoding($false)", "comprobar.ps1",
                  '"-m", "pip", "install", "-e", "."', '"-3.12", "-m", "venv"',
                  "ConvertFrom-Json", "ConvertTo-Json", "Recargar-Path", "-1978335189",
                  "-1978335135", "--skip-worktree", "registrar_dlls_nvidia"):
        assert clave in instalar, clave


def test_gitignore_deja_fuera_marca_y_videos():
    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        pytest.skip("sin git")

    def ignorado(ruta: str) -> bool:
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", ruta],
                              cwd=RAIZ).returncode == 0

    for ruta in ("Marca/logo.png", "Marca/cortinilla_vertical.mp4", "Marca/fuentes/Marca.ttf",
                 "Proyectos/x/bruto/E01_T01_H.mp4", ".claude/settings.local.json"):
        assert ignorado(ruta), ruta
    for ruta in ("Marca/README.md", "Marca/marca.json", ".claude/settings.json",
                 "config.json", "estudio.cmd"):
        assert not ignorado(ruta), ruta


def test_editar_todo_un_subagente_por_pieza_en_secuencia():
    texto = (RAIZ / ".claude" / "skills" / "editar-todo" / "SKILL.md").read_text(encoding="utf-8")
    assert "subagente" in texto and "Nunca en paralelo" in texto


def test_instalador_para_cmd_y_sin_msstore():
    cmd = (RAIZ / "instalar.cmd").read_bytes()
    assert b"\r\n" in cmd and b"-ExecutionPolicy Bypass" in cmd and b"instalar.ps1" in cmd
    instalar = (RAIZ / "instalar.ps1").read_text(encoding="utf-8-sig")
    # msstore falla en redes con inspección de certificados: solo la fuente winget
    assert "--source winget" in instalar
