# Estudio de edición de video autónomo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un repositorio que, clonado en un PC Windows y abierto en VS Code con Claude Code, permite a Claude editar solo piezas de marketing (material de 2 cámaras + guion) y dejar en cada carpeta los videos finales en 9:16, 4:5 y 16:9, en versión completa y de 30 s, con subtítulos palabra a palabra, logo, cortinilla y proyectos para Premiere/Resolve.

**Architecture:** Un paquete Python `estudio` (CLI `python -m estudio <comando>`) hace todo lo determinista: inventario, normalización, sincronización, análisis, validación del montaje, subtítulos, render, exportación y control de calidad. Las decisiones creativas (qué toma, qué orden, qué planos sobre la voz en off) las toma Claude escribiendo `_trabajo/montaje.json`, guiado por `CLAUDE.md` y skills en `.claude/skills/`. Cada paso cachea su salida en `_trabajo/` para poder reanudar.

**Tech Stack:** Python ≥3.11, FFmpeg/ffprobe (libass), faster-whisper, PySceneDetect (opencv-headless), numpy/scipy, OpenTimelineIO + otio-fcp-adapter + otio-fcpx-xml-adapter, python-docx, pypdf, pytest. PowerShell para instalación en Windows.

**Spec:** `docs/superpowers/specs/2026-12-03-editor-video-design.md`

## Global Constraints

- Nunca escribir, mover ni borrar nada dentro de `<pieza>/bruto/`, `<pieza>/locucion/`, `<pieza>/musica/` ni el guion. Todo escritor de archivos pasa por `rutas.ruta_escribible()` (Task 1).
- Nada sube a internet. `Proyectos/` en `.gitignore`.
- Código multiplataforma: `pathlib`, sin comandos de shell de Linux; FFmpeg se invoca con `subprocess.run([...])` (lista, nunca `shell=True`).
- Rutas con espacios, acentos y `:` de Windows: dentro de filtergraphs de FFmpeg usar solo nombres relativos con `cwd` en el directorio del archivo (ver Review Focus 1).
- Formatos de salida: `9x16`=1080×1920, `4x5`=1080×1350, `16x9`=1920×1080; H.264 (`libx264 -crf 18 -preset medium -pix_fmt yuv420p`), AAC 192k 48 kHz, `+faststart`.
- FPS de salida: 25 si el material es 25/50, si no 30.
- Audio final: −14 LUFS integrado, true peak ≤ −1 dBTP (loudnorm en 2 pasadas).
- Duraciones: versión `completa` ≤ 60 s; versión `30s` ≤ 30 s (ambas incluyendo cortinilla).
- Entregables por defecto: formatos `["9x16","4x5","16x9"]` × versiones `["completa","30s"]`, configurables en `config.json` y por pieza en `notas.txt` (línea `entregables: ...`).
- Nombre de entregable: `entregables/<version>_<formato>.mp4` (p. ej. `completa_9x16.mp4`, `30s_4x5.mp4`).
- Revisión: máximo 3 iteraciones; si falla, los entregables van a `entregables/REVISAR/`.
- Textos de usuario (CLI, informes, skills, README) en español.
- Tests no dependen de red ni del modelo de Whisper: la transcripción se inyecta (`Transcriptor` falso).

## Review Focus

1. **Rutas Windows con espacios/acentos (`D:\Marketing\Pieza ñandú 1\`)** en filtros `subtitles=`/`movie=` → deben funcionar. Test `test_render_ruta_con_espacios_y_acentos` en Task 9.
2. **Una sola cámara** (solo vertical o solo horizontal) → se generan igualmente los 3 formatos reencuadrando. Tests `test_inventario_una_camara` (Task 2) y `test_render_reencuadre_desde_vertical` (Task 9).
3. **Montaje inválido escrito por Claude** (salida > duración del clip, corte a mitad de palabra, clip inexistente, versión que excede su duración) → errores claros en español, no crash ni render roto. Tests en Task 7.
4. **Sesión interrumpida y relanzada** → no repite normalización ni transcripción ya hechas. Test `test_analisis_usa_cache` (Task 5) y `test_normalizar_usa_cache` (Task 3).
5. **Material de móvil VFR y fps mezclados** → se normaliza a CFR antes de cortar; cortes caen en el frame correcto. Test `test_normalizar_vfr_a_cfr` (Task 3).

---

## File Structure

```
pyproject.toml                         paquete "estudio", package-dir herramientas/
requirements.txt
herramientas/estudio/__init__.py
herramientas/estudio/__main__.py       → cli.main()
herramientas/estudio/cli.py            subcomandos (Task 12)
herramientas/estudio/rutas.py          estructura de pieza, guard de escritura (T1)
herramientas/estudio/config.py         Config, Marca (T1)
herramientas/estudio/ffmpeg.py         wrappers ffprobe/ffmpeg (T1)
herramientas/estudio/inventario.py     clips, cámaras, nombres, estado (T2)
herramientas/estudio/normalizar.py     CFR + proxies (T3)
herramientas/estudio/sincronizar.py    desfase por audio (T4)
herramientas/estudio/analisis.py       silencios, planos, fotogramas, transcripción (T5)
herramientas/estudio/guion.py          lectura y escenas (T6)
herramientas/estudio/montaje.py        esquema, validación, ajuste a palabras (T7)
herramientas/estudio/subtitulos.py     ASS palabra a palabra + SRT (T8)
herramientas/estudio/render.py         entregables (T9)
herramientas/estudio/exportar.py       Premiere/Resolve (T10)
herramientas/estudio/revision.py       control de calidad (T11)
tests/conftest.py, tests/sinteticos.py generador de material sintético (T1)
tests/test_*.py
CLAUDE.md, .claude/settings.json, .claude/skills/*/SKILL.md (T13)
config.json, Marca/marca.json, Marca/README.md (T13)
instalar.ps1, comprobar.ps1, estudio.cmd, README.md, .gitignore (T13)
```

---

### Task 1: Base del paquete, configuración, rutas seguras y material sintético

**Files:**
- Create: `pyproject.toml`, `requirements.txt`, `.gitignore`, `herramientas/estudio/{__init__,__main__,rutas,config,ffmpeg}.py`, `tests/conftest.py`, `tests/sinteticos.py`, `tests/test_base.py`

**Interfaces:**
- Produces:
  - `rutas.Pieza(raiz: Path)` con propiedades `bruto, locucion, musica, trabajo, entregables, revisar, informe, notas` (Path) y `guion() -> Path | None` (primer `guion.{txt,md,docx,pdf}`).
  - `rutas.ruta_escribible(pieza: Pieza, destino: Path) -> Path` — devuelve `destino` resuelto; lanza `RutaProtegida` si cae dentro de `bruto/`, `locucion/`, `musica/`, o es el guion; o fuera de `pieza.raiz`.
  - `config.Config` (dataclass): `proyectos: Path`, `formatos: list[str]`, `versiones: list[str]`, `whisper_modelo: str`, `whisper_dispositivo: str`, `patrones_nombre: list[str]`. `config.cargar_config(raiz_repo: Path) -> Config` (valores por defecto si falta `config.json`).
  - `config.Marca` (dataclass): `logo: Path|None`, `cortinillas: dict[str, Path]` (claves `vertical`, `horizontal`), `fuente: Path|None`, `fuente_nombre: str`, `color_texto: str`, `color_resaltado: str`, `color_borde: str`, `tamano_relativo: float`, `logo_posicion: str`, `logo_ancho_relativo: float`, `logo_margen_relativo: float`, `zonas_seguras: dict[str, dict]` (por formato: `abajo`, `arriba` en fracción de alto). `config.cargar_marca(dir_marca: Path) -> Marca`.
  - `ffmpeg.sondear(ruta: Path) -> dict` (ffprobe JSON streams+format); `ffmpeg.ejecutar(args: list[str], cwd: Path|None=None) -> subprocess.CompletedProcess` (lanza `ErrorFFmpeg` con stderr en español si falla).
  - `tests/sinteticos.py`: `crear_toma(ruta, ancho, alto, duracion, fps=30, patron_audio_semilla=0, desfase=0.0, vfr=False)` — video `testsrc2` + audio con ráfagas pseudoaleatorias deterministas por semilla (para sincronizar); `crear_pieza(tmp, camaras=("horizontal","vertical"), escenas=2, tomas=2) -> Pieza` con nombres `E01_T01_H.mp4` / `E01_T01_V.mp4`, `guion.txt` con `ESCENA 1`, `ESCENA 2`; `crear_marca(tmp) -> Path` con logo PNG, cortinillas 1 s, fuente DejaVuSans copiada.

- [ ] **Step 1:** Tests en `tests/test_base.py`:
  - `test_ruta_escribible_rechaza_bruto`: `ruta_escribible(p, p.bruto/"x.mp4")` lanza `RutaProtegida`; también para `p.raiz/"../fuera.txt"` y para el guion.
  - `test_ruta_escribible_acepta_trabajo`: devuelve ruta dentro de `_trabajo`.
  - `test_cargar_config_por_defecto`: sin `config.json` → `formatos == ["9x16","4x5","16x9"]`, `versiones == ["completa","30s"]`, `whisper_modelo == "small"`, `whisper_dispositivo == "cpu"`.
  - `test_cargar_marca`: con `crear_marca` → `logo.exists()`, `zonas_seguras["9x16"]["abajo"] == 0.25`, `["4x5"]["abajo"] == 0.15`, `["16x9"]["abajo"] == 0.10`.
  - `test_sintetico_tiene_audio_y_video`: `sondear` de una toma creada tiene un stream de video 1920×1080 y uno de audio.
- [ ] **Step 2:** `pytest tests/test_base.py -v` → FAIL (módulos no existen).
- [ ] **Step 3:** Implementar. Valores por defecto de marca: `color_texto "#FFFFFF"`, `color_resaltado "#FFD400"`, `color_borde "#000000"`, `tamano_relativo 0.055` (fracción del ancho), `logo_posicion "arriba_derecha"`, `logo_ancho_relativo 0.14`, `logo_margen_relativo 0.04`. `pyproject.toml` con `[tool.setuptools] package-dir = {"" = "herramientas"}`, `requires-python = ">=3.11"`, dependencias de `requirements.txt`. `.gitignore`: `Proyectos/`, `.venv/`, `__pycache__/`, `*.mp4` fuera de `Marca/`, `_trabajo/`.
- [ ] **Step 4:** `pip install -e . pytest && pytest tests/test_base.py -v` → PASS.
- [ ] **Step 5:** Commit `feat: base del paquete, config, rutas protegidas y material sintético`.

### Task 2: Inventario y estado de la pieza

**Files:** Create `herramientas/estudio/inventario.py`, `tests/test_inventario.py`

**Interfaces:**
- Consumes: `Pieza`, `Config.patrones_nombre`, `ffmpeg.sondear`.
- Produces:
  - `Camara` (dataclass): `ruta: Path, ancho: int, alto: int, fps: float, duracion: float, vfr: bool, orientacion: str ("vertical"|"horizontal"), normalizado: Path|None = None, proxy: Path|None = None`.
  - `Clip`: `id: str` (p. ej. `"E01_T02"`), `escena: str`, `toma: str`, `camaras: dict[str, Camara]`, `desfases: dict[str, float]` (segundos a sumar al tiempo de referencia para obtener el tiempo en esa cámara; referencia tiene 0.0), `referencia: str` (`"horizontal"` si existe, si no `"vertical"`).
  - `Inventario`: `clips: list[Clip]`, `locuciones: list[Path]`, `musica: list[Path]`, `sin_clasificar: list[Path]`, `avisos: list[str]`; `guardar(ruta)` / `Inventario.cargar(ruta)` (JSON).
  - `crear_inventario(pieza: Pieza, cfg: Config) -> Inventario`.
  - `parsear_nombre(nombre: str, patrones: list[str]) -> tuple[str, str] | None` → (escena, toma) normalizados sin ceros a la izquierda.
  - `estado_pieza(pieza: Pieza) -> str` ∈ `"sin_material" | "sin_guion" | "pendiente" | "hecha" | "revisar"`.
- Patrones por defecto (en `Config`): `r"(?i)(?:^|[^a-z])(?:e|esc|escena|s|sc)[ _-]?(?P<escena>\d+)[^0-9]*?(?:t|tk|toma|take)[ _-]?(?P<toma>\d+)"`, y `r"(?P<escena>\d+)[ _.-](?P<toma>\d+)"`.

- [ ] **Step 1:** Tests:
  - `test_parsear_nombre`: `"E03_T02_H.mp4"→("3","2")`, `"Escena 12 toma 1.MOV"→("12","1")`, `"sc1-tk4.mp4"→("1","4")`, `"IMG_2201.mp4"→None`.
  - `test_inventario_dos_camaras`: pieza sintética 2 escenas × 2 tomas × 2 cámaras → 4 clips, cada uno con `camaras.keys() == {"horizontal","vertical"}`, `referencia == "horizontal"`.
  - `test_inventario_una_camara`: solo vertical → `referencia == "vertical"`, sin avisos de error.
  - `test_inventario_no_clasificados`: `IMG_2201.mp4` va a `sin_clasificar` y genera aviso.
  - `test_inventario_duplicado`: dos archivos horizontales con misma escena/toma → aviso que nombra ambos archivos; se usa el más largo.
  - `test_estado_pieza`: sin bruto→`sin_material`; sin guion→`sin_guion`; con ambos→`pendiente`; con `entregables/completa_9x16.mp4`→`hecha`; con `entregables/REVISAR/`→`revisar`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implementar. Orientación: `alto > ancho` → vertical (tener en cuenta `side_data` rotation de móvil: rotación ±90 intercambia ancho/alto). VFR: `r_frame_rate != avg_frame_rate` (diferencia > 1 %). Extensiones video: `.mp4 .mov .m4v .mkv .mts .avi`; audio (locución/música): `.wav .mp3 .m4a .aac .flac`.
- [ ] **Step 4:** `pytest tests/test_inventario.py -v` → PASS.
- [ ] **Step 5:** Commit `feat: inventario de material y estado de pieza`.

### Task 3: Normalización CFR y proxies

**Files:** Create `herramientas/estudio/normalizar.py`, `tests/test_normalizar.py`

**Interfaces:**
- Consumes: `Inventario`, `Camara`, `ffmpeg.ejecutar`.
- Produces: `fps_salida(inv: Inventario) -> int` (25 o 30); `normalizar(pieza: Pieza, inv: Inventario) -> Inventario` — rellena `Camara.normalizado` (`_trabajo/normalizado/<clip>_<orient>.mp4`, CFR al fps de salida, H.264 crf 16, audio PCM→AAC 48 kHz, rotación aplicada) y `Camara.proxy` (`_trabajo/proxies/<clip>_<orient>.mp4`, lado corto 360 px). No rehace si el archivo existe y su `mtime` ≥ origen.

- [ ] **Step 1:** Tests: `test_normalizar_vfr_a_cfr` (toma sintética `vfr=True` → normalizado con `r_frame_rate == avg_frame_rate == "30/1"` y duración ±0.1 s); `test_normalizar_usa_cache` (segunda llamada no invoca `ffmpeg.ejecutar` — monkeypatch contador); `test_fps_salida` (material 25 fps → 25; 29.97/60 → 30).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implementar. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: normalización CFR y proxies con caché`.

### Task 4: Sincronización de cámaras por audio

**Files:** Create `herramientas/estudio/sincronizar.py`, `tests/test_sincronizar.py`

**Interfaces:**
- Consumes: `Clip` con `Camara.normalizado`.
- Produces: `calcular_desfase(ref: Path, otra: Path, max_desfase: float = 10.0) -> tuple[float, float]` → (desfase_segundos, confianza 0–1); `sincronizar(inv: Inventario) -> Inventario` rellena `Clip.desfases` y añade aviso si confianza < 0.3.
- Algoritmo: extraer audio mono 8 kHz con ffmpeg a numpy (pipe `-f s16le`), envolvente RMS en ventanas de 10 ms, correlación cruzada normalizada (`scipy.signal.correlate`, modo `full`) limitada a ±`max_desfase`; confianza = pico / segundo pico fuera de ±0.2 s, mapeada a 0–1. Desfase positivo = el evento aparece más tarde en `otra`.

- [ ] **Step 1:** Tests: `test_desfase_conocido` (misma semilla, `otra` con `desfase=0.42` → resultado 0.42 ± 0.02, confianza > 0.5); `test_desfase_negativo` (−1.3 ± 0.02); `test_sin_relacion` (semillas distintas → confianza < 0.3 y aviso).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: sincronización de cámaras por correlación de audio`.

### Task 5: Análisis (silencios, planos, fotogramas, transcripción)

**Files:** Create `herramientas/estudio/analisis.py`, `tests/test_analisis.py`

**Interfaces:**
- Produces:
  - `Palabra` (dataclass): `texto: str, inicio: float, fin: float, prob: float`.
  - `Transcriptor` (Protocol): `transcribir(audio: Path) -> list[Palabra]`.
  - `TranscriptorWhisper(modelo: str, dispositivo: str)` — faster-whisper, `language="es"`, `word_timestamps=True`, `vad_filter=True`, `compute_type` `"int8"` en cpu / `"float16"` en cuda.
  - `analizar_clip(pieza, clip: Clip, transcriptor: Transcriptor) -> dict` y escribe `_trabajo/analisis/<clip.id>.json` con claves: `id, escena, toma, duracion, palabras[{texto,inicio,fin,prob}], texto, silencios[[ini,fin]], planos[[ini,fin]], fotogramas[{t, ruta}]`. Tiempos en la cámara de referencia. Usa proxy de referencia para planos/fotogramas, normalizado para audio.
  - `analizar_audio(pieza, ruta: Path, transcriptor) -> dict` para locuciones → `_trabajo/analisis/locucion_<stem>.json` (mismas claves sin planos/fotogramas).
  - `analizar_pieza(pieza, inv, transcriptor) -> list[dict]` — salta los JSON existentes más nuevos que su fuente.
- Silencios: `silencedetect=noise=-35dB:d=0.4`. Planos: PySceneDetect `ContentDetector()`. Fotogramas: inicio de cada plano + cada 2 s, máx. 40 por clip, 480 px de ancho, JPG en `_trabajo/fotogramas/<clip.id>/t_<seg>.jpg`.

- [ ] **Step 1:** Tests con `TranscriptorFalso` (devuelve palabras fijas): `test_analizar_clip_estructura` (JSON con todas las claves, `texto == " ".join(palabras)`, ≥1 fotograma existe); `test_silencios_detectados` (toma sintética con silencio 1.0–2.0 s → un silencio que cubre ese rango ±0.1); `test_analisis_usa_cache` (2ª llamada no llama al transcriptor).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: análisis de clips con caché y transcripción inyectable`.

### Task 6: Guion

**Files:** Create `herramientas/estudio/guion.py`, `tests/test_guion.py`

**Interfaces:**
- Produces: `EscenaGuion` (`numero: str, titulo: str, texto: str`); `leer_texto(ruta: Path) -> str` (txt/md, docx con python-docx, pdf con pypdf); `dividir_escenas(texto: str) -> list[EscenaGuion]`; `procesar_guion(pieza) -> list[EscenaGuion]` que escribe `_trabajo/guion.json`.
- Cabecera de escena: línea que casa `(?im)^\s*(?:escena|esc\.?|scene|sc\.?)\s*(\d+)\b(.*)$` o `^\s*(\d+)\s*[.)\-–]\s+(.*)$`. Texto antes de la primera escena se descarta salvo que no haya ninguna (entonces una sola escena `"1"` con todo).

- [ ] **Step 1:** Tests: `test_dividir_escenas_formato_escena` ("ESCENA 1 – EXT. PLAYA\nVOZ EN OFF: hola\nESCENA 2\n..." → 2 escenas, `numero=="1"`, `"hola" in texto`); `test_dividir_numerado` ("1. Intro\n...\n2. Producto" → 2); `test_sin_cabeceras` → 1 escena; `test_leer_docx` (docx creado en el test).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: lectura de guion y división en escenas`.

### Task 7: Montaje: esquema, validación y ajuste a palabras

**Files:** Create `herramientas/estudio/montaje.py`, `tests/test_montaje.py`

**Interfaces:**
- Formato `_trabajo/montaje.json` (lo escribe Claude):
```json
{"version": 1,
 "versiones": {
   "completa": {
     "cortes": [{"clip": "E01_T02", "entrada": 1.20, "salida": 4.85, "audio": true, "motivo": "mejor dicción"}],
     "locucion": [{"archivo": "locucion/vo.wav", "entrada": 0.0, "salida": 6.2, "en": 4.10}],
     "musica": {"archivo": "musica/tema.mp3", "volumen_db": -20} },
   "30s": { ... } } }
```
  `entrada/salida` en tiempo de la cámara de referencia del clip; `audio:false` = plano sin su sonido (cobertura de voz en off); `locucion.en` = segundo del timeline donde empieza; `archivo` también puede ser un clip (`"clip:E05_T01"`) cuando la voz en off va dentro de un video; `musica` puede ser `null`.
- Produces: `Corte`, `TramoLocucion`, `VersionMontaje`, `Montaje` (dataclasses) ; `cargar_montaje(pieza) -> Montaje`; `validar(montaje, inv, analisis: dict[str, dict], duracion_cortinilla: float) -> list[str]` (errores; vacío = válido); `ajustar_a_palabras(montaje, analisis, margen=0.08) -> Montaje` (si un borde cae dentro de una palabra, lo mueve al hueco más cercano y añade `margen`); `duracion(version) -> float`.
- Límite de duración: `duracion(version) + duracion_cortinilla ≤ {"completa": 60, "30s": 30}[nombre]` (otras versiones: número en el nombre, p. ej. `15s`).

- [ ] **Step 1:** Tests (mensajes en español, se comprueba con `in`): `test_clip_inexistente` ("E09_T01" no existe → error que contiene "E09_T01"); `test_salida_mayor_que_duracion`; `test_entrada_mayor_que_salida`; `test_version_excede_duracion` (completa de 62 s → error con "60"); `test_locucion_fuera_de_timeline`; `test_archivo_musica_no_existe`; `test_montaje_valido_sin_errores`; `test_ajustar_a_palabras` (palabra 1.00–1.40, corte con `salida=1.20` → `salida == 1.48`); `test_json_malformado` (`cargar_montaje` lanza `MontajeInvalido` con la línea del error).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: esquema y validación del montaje`.

### Task 8: Subtítulos palabra a palabra

**Files:** Create `herramientas/estudio/subtitulos.py`, `tests/test_subtitulos.py`

**Interfaces:**
- Consumes: `VersionMontaje`, `analisis` (palabras por clip y por locución), `Marca`.
- Produces:
  - `palabras_timeline(version, analisis) -> list[Palabra]` — palabras de cortes con `audio:true` y de tramos de locución, recortadas al tramo y desplazadas a tiempo de timeline; ordenadas.
  - `generar_subtitulos(pieza, nombre_version, version, analisis) -> Path` — escribe `_trabajo/subtitulos_<version>.json` (lista editable `{texto, inicio, fin}`); si ya existe y es más nuevo que `montaje.json`, se respeta (Claude puede haber corregido texto).
  - `agrupar(palabras, max_palabras=3, max_caracteres=18, pausa_corte=0.35) -> list[list[Palabra]]`.
  - `escribir_ass(grupos, formato: str, marca: Marca, destino: Path)` — `PlayResX/PlayResY` = resolución del formato; estilo con `fuente_nombre`, tamaño `tamano_relativo × ancho`, contorno 4, texto en MAYÚSCULAS; un evento `Dialogue` por palabra con el grupo completo y la palabra activa coloreada con `{\c&H..&}` de `color_resaltado`; posición `\an2` con `MarginV = zonas_seguras[formato]["abajo"] × alto`.
  - `escribir_srt(palabras, destino: Path)` — frases de ≤ 42 caracteres.
  - Conversión de color `"#RRGGBB"` → ASS `&H00BBGGRR`.

- [ ] **Step 1:** Tests: `test_palabras_timeline_desplaza` (corte 1.0–3.0 de clip con palabra 1.5–1.9, segundo corte empieza en t=2.0 → palabra en 0.5–0.9; palabras fuera del corte excluidas); `test_agrupar_respeta_limites`; `test_ass_resaltado` (archivo contiene `PlayResX: 1080`, `PlayResY: 1920`, `MarginV` = 480 para 9x16, color resaltado `&H0000D4FF` y un `Dialogue` por palabra); `test_srt_formato` (índices, `00:00:00,500 --> ...`); `test_respeta_subtitulos_editados`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: subtítulos palabra a palabra con estilo de marca`.

### Task 9: Render de entregables

**Files:** Create `herramientas/estudio/render.py`, `tests/test_render.py`

**Interfaces:**
- Consumes: `Inventario` (con normalizados y desfases), `Montaje`, `Marca`, `subtitulos` de Task 8.
- Produces:
  - `FORMATOS = {"9x16": (1080,1920,"vertical"), "4x5": (1080,1350,"vertical"), "16x9": (1920,1080,"horizontal")}`.
  - `camara_para(clip: Clip, formato: str) -> tuple[Camara, str]` → (cámara, modo) con modo `"directo"` si la orientación preferida existe, `"recorte"` si hay que reencuadrar desde la otra (centro).
  - `render_entregable(pieza, inv, montaje, nombre_version, formato, marca, fps, destino: Path) -> Path`.
  - `render_todo(pieza, inv, montaje, cfg, marca, destino_dir: Path) -> list[Path]` — además escribe `entregables/<version>.srt` con `escribir_srt`.
- Pasos de `render_entregable` (en `_trabajo/render/<version>_<formato>/`, `cwd` ahí y rutas relativas/copias para filtros):
  1. Por corte: segmento de la cámara elegida en `[entrada+desfase, salida+desfase]`, escalado+recorte a la resolución (`scale=...:force_original_aspect_ratio=increase,crop=W:H`), fps fijo, audio del clip si `audio:true` si no silencio; fundido de audio 15 ms en entrada y salida. Corte preciso (`-ss` tras `-i` o re-encode).
  2. Concatenar segmentos (concat demuxer, mismos parámetros).
  3. Mezcla de audio: pista de clips + tramos de locución (`adelay` a `en`) + música en bucle a `volumen_db` con ducking (`sidechaincompress`) frente a voz.
  4. Quemar ASS (`subtitles=subs.ass:fontsdir=fuentes`), superponer logo (`overlay`) según `logo_posicion` / ancho / margen.
  5. Añadir cortinilla de la orientación (para 4x5: la vertical escalada+recortada); sin logo ni subtítulos sobre ella.
  6. Loudnorm 2 pasadas a I=−14, TP=−1, LRA=11; salida con parámetros de Global Constraints.
- Escribe en `destino` solo vía `ruta_escribible`.

- [ ] **Step 1:** Tests (pieza sintética, montaje válido de 2 cortes, sin red): `test_render_9x16` (sale 1080×1920, fps 30, duración = montaje + cortinilla ±0.1, stream de audio); `test_render_16x9_usa_horizontal` (`camara_para` → horizontal, `"directo"`); `test_render_reencuadre_desde_vertical` (solo vertical → 16x9 en modo `"recorte"`, resolución 1920×1080); `test_render_ruta_con_espacios_y_acentos` (pieza en `tmp/"Pieza ñandú 1"` → render OK); `test_render_loudness` (medir con `ebur128` → −14 ± 1 LU); `test_render_desfase_aplicado` (cámara vertical con desfase 0.42 → el fotograma del inicio del corte coincide: comparar el contador de `testsrc2` mediante `sondear`/hash de frame del segmento frente a extracción directa en `entrada+0.42`); `test_render_no_escribe_en_bruto`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS (`pytest tests/test_render.py -v`, puede tardar ~1–2 min).
- [ ] **Step 5:** Commit `feat: render de entregables con subtítulos, logo, cortinilla y loudnorm`.

### Task 10: Exportar proyectos Premiere / Resolve

**Files:** Create `herramientas/estudio/exportar.py`, `tests/test_exportar.py`

**Interfaces:**
- Produces: `timeline_otio(inv, version, nombre, fps, orientacion: str) -> otio.schema.Timeline` — pista V1 con los cortes (referencias a los **originales** de `bruto/` en la cámara de la orientación, tiempos + desfase), pista A1 audio de clips, A2 locución, A3 música; `exportar(pieza, inv, montaje, fps) -> list[Path]` escribe por versión `entregables/<version>_premiere_<orient>.xml` (adaptador `fcp_xml`) y `entregables/<version>_resolve_<orient>.fcpxml` (adaptador `fcpx_xml`), para orientación vertical y horizontal disponibles.

- [ ] **Step 1:** Tests: `test_timeline_cortes` (n.º de clips en V1 == n.º de cortes, `source_range` del primero == entrada+desfase a fps); `test_exportar_archivos_validos` (ambos archivos existen y se vuelven a leer con `otio.adapters.read_from_file` sin error; las rutas de media apuntan a `bruto/`).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: exportación de proyectos para Premiere y Resolve`.

### Task 11: Revisión de calidad

**Files:** Create `herramientas/estudio/revision.py`, `tests/test_revision.py`

**Interfaces:**
- Consumes: entregables renderizados, `Montaje`, guion (`EscenaGuion`), `Transcriptor`.
- Produces: `revisar_entregable(pieza, ruta: Path, version: VersionMontaje, nombre_version, formato, transcriptor, texto_guion: str, duracion_cortinilla: float) -> dict` y `revisar_todo(...) -> dict` que escribe `_trabajo/revision.json`. Claves por entregable: `ok: bool`, `problemas: list[str]`, `resolucion`, `duracion`, `lufs`, `true_peak`, `similitud_guion` (0–1, 1 − WER por palabras normalizadas sin tildes/puntuación, sobre las palabras que aparecen en el guion), `fotogramas: list[str]` (rutas en `_trabajo/revision/<entregable>/`: 0.2 s antes y después de cada corte, un fotograma a mitad de cada grupo de subtítulos, primer fotograma de la cortinilla).
- Umbrales para `ok`: resolución exacta del formato; duración ≤ límite; `lufs` −14 ± 1; `true_peak ≤ −1.0`; `similitud_guion ≥ 0.85` (solo si hay texto hablado); sin silencios > 1.5 s fuera de la cortinilla.
- `contar_iteracion(pieza) -> int` (lleva `_trabajo/iteraciones.txt`); `mover_a_revisar(pieza)` mueve entregables a `entregables/REVISAR/`; `versionar_entregables(pieza)` renombra `entregables/` existente a `entregables_v<N>/` (para re-editar).

- [ ] **Step 1:** Tests: `test_revision_ok` (render de Task 9 + `TranscriptorFalso` con el texto del guion → `ok`); `test_revision_detecta_volumen` (video a −30 LUFS → problema que contiene "volumen"); `test_revision_detecta_duracion`; `test_similitud_guion` ("hola qué tal" vs "Hola, que tal." → 1.0); `test_mover_a_revisar`; `test_versionar_entregables` (2 veces → `entregables_v1`, `entregables_v2`).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: control de calidad automático`.

### Task 12: CLI y prueba de extremo a extremo

**Files:** Create `herramientas/estudio/cli.py`, `herramientas/estudio/__main__.py`, `tests/test_cli.py`

**Interfaces:**
- Subcomandos (`python -m estudio <cmd> [pieza]`; `pieza` = ruta o nombre dentro de `cfg.proyectos`); toda salida para Claude como texto breve en español + rutas de JSON:
  - `comprobar` — ffmpeg/ffprobe con libass, paquetes Python, modelo Whisper descargable/cargado, GPU, archivos de `Marca/`, carpeta de proyectos. Código salida ≠0 si falta algo crítico.
  - `estado` — lista piezas con su `estado_pieza`.
  - `nueva-pieza <nombre>` — crea `bruto/`, `locucion/`, `musica/`, `guion.txt` (plantilla con `ESCENA 1`…) y `notas.txt` (plantilla con `entregables:` comentado).
  - `preparar <pieza>` — inventario → normalizar → sincronizar → guion → analizar; imprime resumen (clips por escena, avisos) y rutas de `_trabajo/inventario.json`, `guion.json`, `analisis/`.
  - `validar <pieza>` — valida y ajusta `montaje.json`, imprime errores o "Montaje válido".
  - `render <pieza>` — subtítulos (si no existen) → render_todo → exportar.
  - `revisar <pieza>` — revisar_todo, imprime problemas y fotogramas a mirar; incrementa iteración.
  - `cerrar <pieza> --ok|--revisar` — en `--revisar` llama `mover_a_revisar`.
  - `reeditar <pieza>` — `versionar_entregables` y borra `_trabajo/montaje.json`, `subtitulos_*.json`, `iteraciones.txt` (conserva análisis).
  - Opción global `--transcriptor-falso <json>` (solo tests).
- `notas.txt`: línea `entregables: 9x16, 16x9 | completa, 15s` sobrescribe formatos/versiones de la pieza.

- [ ] **Step 1:** Tests: `test_nueva_pieza`; `test_estado`; `test_flujo_completo` (pieza sintética 2 cámaras → `preparar` con transcriptor falso → escribir `montaje.json` mínimo válido con versiones `completa` y `30s` → `validar` "Montaje válido" → `render` → 6 mp4 + 8 proyectos (2 versiones × 2 orientaciones × 2 editores) + `completa.srt` y `30s.srt` → `revisar` ok → `estado` "hecha"); `test_notas_entregables`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** `pytest -v` (suite completa) → PASS.
- [ ] **Step 5:** Commit `feat: CLI del estudio y prueba de extremo a extremo`.

### Task 13: Espacio de trabajo de Claude, instalación Windows y documentación

**Files:** Create `CLAUDE.md`, `.claude/settings.json`, `.claude/skills/{editar-todo,editar-pieza,criterios-montaje,revisar-final,nueva-pieza}/SKILL.md`, `config.json`, `Marca/marca.json`, `Marca/README.md`, `instalar.ps1`, `comprobar.ps1`, `estudio.cmd`, `README.md`; Test: `tests/test_espacio.py`

**Contenido decidido:**
- `CLAUDE.md`: rol ("editor profesional de contenido para Meta y TikTok"), reglas inquebrantables = anti-objetivos del spec §5, flujo obligatorio por pieza: `preparar` → leer `guion.json`, `inventario.json`, `analisis/*.json` y mirar fotogramas → escribir `montaje.json` (formato de Task 7, con `motivo` en cada corte) → `validar` → `render` → `revisar` y mirar los fotogramas indicados → corregir (máx. 3) → `cerrar` → escribir `INFORME.md`. Cómo invocar la CLI en Windows: `estudio.cmd <cmd>`.
- `editar-todo`: `estudio.cmd estado` → por cada `pendiente`, aplicar `editar-pieza` (con subagente por pieza si hay más de una) → resumen final.
- `editar-pieza`: los pasos anteriores en detalle, incluida la versión de 30 s y cómo elegir toma vertical/horizontal (es el mismo clip; se decide una vez).
- `criterios-montaje`: gancho en 0–3 s; un mensaje por pieza; anuncios: problema→producto→beneficio→llamada a la acción; testimonios: frase más potente primero; voz en off: cubrir con planos indicados en la escena del guion, cambiar de plano cada 1.5–3 s; elegir toma: texto fiel al guion > dicción > energía > encuadre/foco > ruido; no cortar a mitad de palabra; 30 s: gancho + mensaje clave + CTA.
- `revisar-final`: checklist (subtítulos legibles y no tapados, logo visible, cortinilla presente, sin saltos, sin cortes bruscos de audio, texto = guion) y cómo corregir el texto en `subtitulos_<version>.json`.
- `nueva-pieza`: ejecutar `estudio.cmd nueva-pieza <nombre>` y explicar al usuario qué poner en cada carpeta.
- `.claude/settings.json`: `permissions.allow`: `Bash(estudio.cmd:*)`, `Bash(./estudio.cmd:*)`, `Bash(.venv/Scripts/python.exe -m estudio:*)`, `PowerShell(.\\estudio.cmd:*)`, `Read`, `Edit(Proyectos/**/_trabajo/**)`, `Write(Proyectos/**/_trabajo/**)`, `Write(Proyectos/**/INFORME.md)`; `permissions.deny`: `Edit(Proyectos/**/bruto/**)`, `Write(Proyectos/**/bruto/**)`, `Edit(Proyectos/**/locucion/**)`, `Write(Proyectos/**/locucion/**)`, `Edit(Proyectos/**/musica/**)`, `Write(Proyectos/**/musica/**)`, `Bash(git push:*)`.
- `config.json`: `{"proyectos": "Proyectos", "formatos": [...], "versiones": [...], "whisper": {"modelo": "small", "dispositivo": "cpu"}, "patrones_nombre": [...]}` (valores de Task 1/2).
- `instalar.ps1`: `winget install -e --id Gyan.FFmpeg` y `Python.Python.3.12` si faltan; recargar PATH; crear `.venv`; `pip install -e .`; si `nvidia-smi` existe → instalar `nvidia-cublas-cu12 nvidia-cudnn-cu12` y escribir en `config.json` `dispositivo "cuda"`, `modelo "medium"`; descargar modelo Whisper (`python -c "from faster_whisper import WhisperModel; WhisperModel('<modelo>')"`); crear `Proyectos/`; ejecutar `comprobar.ps1`. Idempotente, mensajes en español.
- `comprobar.ps1` → `.\.venv\Scripts\python.exe -m estudio comprobar`. `estudio.cmd` → `@"%~dp0.venv\Scripts\python.exe" -m estudio %*`.
- `README.md` (español): requisitos (Windows 10/11, VS Code + extensión Claude Code, Git), clonar, `instalar.ps1` (con `Set-ExecutionPolicy -Scope Process Bypass`), llenar `Marca/`, crear pieza, qué poner en cada carpeta, convención de nombres (`E03_T02_H.mp4` / `_V`, cualquier patrón escena+toma vale), pedir "edita todo", dónde salen los entregables, cómo re-editar, qué hacer con `REVISAR`.

- [ ] **Step 1:** Tests `tests/test_espacio.py`: `test_settings_json_valido` (parsea; deny contiene `Write(Proyectos/**/bruto/**)`); `test_skills_tienen_frontmatter` (cada `SKILL.md` empieza con `---` y tiene `name:` y `description:`); `test_config_json_coincide_con_defaults` (`cargar_config` del repo == valores por defecto); `test_marca_json_carga`; `test_comandos_documentados_existen` (todo `estudio.cmd <x>` citado en CLAUDE.md y skills es un subcomando registrado en `cli`).
- [ ] **Step 2:** FAIL. **Step 3:** Escribir los archivos. Revisar `instalar.ps1` con `pwsh` si está disponible (`pwsh -NoProfile -Command "[ScriptBlock]::Create((Get-Content instalar.ps1 -Raw))"` para validar sintaxis); si no lo está, anotarlo.
- [ ] **Step 4:** `pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: espacio de trabajo de Claude, instalador Windows y README`.

### Task 14: Publicar en GitHub

- [ ] **Step 1:** Preguntar al usuario la cuenta/organización y nombre del repo (privado por defecto).
- [ ] **Step 2:** Crear repo con `gh repo create <owner>/<nombre> --private --source . --push` (o añadir remoto si ya existe), push de `main`.
- [ ] **Step 3:** Dar al usuario el enlace y los comandos para clonar en Windows.
