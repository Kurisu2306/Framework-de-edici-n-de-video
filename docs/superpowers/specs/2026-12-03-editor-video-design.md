# Estudio de edición de video autónomo con Claude — Diseño

Fecha: 2026-12-03 · Estado: borrador para aprobación

## 1. Intención

El equipo produce **piezas cortas de marketing** (anuncios, contenido orgánico,
testimonios) para **Meta (Instagram/Facebook, orgánico y pauta) y TikTok**.
Quieren un **espacio de trabajo** donde se deja el material grabado, una carpeta
por pieza, y **Claude lo edita solo**: al terminar, la carpeta contiene los
videos finales listos para publicar, en todos los formatos y duraciones
necesarios. Nadie tiene que editar a mano; el equipo prepara el material, el
guion y la identidad de marca. El resultado debe tener nivel profesional.

## 2. Contexto de producción (respuestas de marketing)

- Se graba con móvil y con cámara.
- **Dos cámaras a la vez**: una horizontal y otra vertical, de la misma escena.
- El audio va dentro del archivo de video.
- **Varias tomas por escena**, identificadas por el nombre del archivo.
- **Siempre hay guion con escenas numeradas.**
- Aprox. mitad diálogo a cámara, mitad **voz en off**. La voz en off puede venir
  dentro de un video o como archivo de audio aparte.
- Duración: hasta 1 minuto; también versiones de 30 s.
- **Siempre con subtítulos quemados en la imagen, estilo palabra a palabra**.
- Música ocasional; no hay biblioteca propia.
- Elementos de marca obligatorios: **logo, cortinilla final, colores y
  tipografía de los subtítulos**.
- Se retoca en Premiere y DaVinci Resolve.

## 3. Objetivos

- Una carpeta por pieza con el material, el guion y (opcional) notas. Claude
  deja dentro todos los entregables.
- Claude trabaja de forma autónoma de principio a fin: analiza, decide el
  montaje, renderiza, revisa su propio resultado y corrige.
- **Un único montaje, varias salidas**: decide los cortes una vez y genera cada
  formato desde la cámara adecuada, sincronizadas por audio.
- Subtítulos palabra a palabra con la marca, colocados fuera de las zonas que
  tapa la interfaz de TikTok/Reels.
- Logo y cortinilla final aplicados siempre.
- Proyecto editable para Premiere y Resolve.
- Todo en local en un PC Windows, con herramientas gratuitas.

## 4. No-objetivos (v1)

- Etalonaje avanzado, VFX, animaciones complejas más allá de subtítulos/logo.
- Generar imágenes, video, voz o música con IA.
- Buscar o licenciar música (se usa solo la que el equipo deje en la carpeta).
- Servicios en la nube de pago; vigilancia automática de carpetas.
- Publicar en Meta/TikTok automáticamente.

## 5. Anti-objetivos (fracaso aunque "funcione")

- **Modificar, mover o borrar el material en bruto.** Nunca.
- Entregar un final que Claude no haya revisado (fotogramas + audio + subtítulos).
- Subir material o videos a internet (incluido GitHub).
- Subtítulos con errores de texto, desincronizados o tapados por la interfaz.
- Logo o cortinilla ausentes, o colores/tipografía distintos a la marca.
- Cortes a mitad de palabra, audio saturado o desequilibrado.
- Que haya que aprobar cada comando: el flujo corre sin pedir permisos.

## 6. Restricciones

- PC Windows 10/11 del equipo (distinto del de desarrollo), con **VS Code +
  extensión Claude Code**. Hardware desconocido: el instalador detecta GPU
  NVIDIA y configura la transcripción en consecuencia; sin GPU funciona en CPU.
- Material de móvil: a menudo **frecuencia de fotogramas variable (VFR)** →
  normalizar a fps constante antes de analizar/montar.
- Mezcla de resoluciones y fps entre cámaras.
- Rutas de Windows con espacios y acentos.

## 7. Enfoques considerados

| Enfoque | Resumen | Decisión |
|---|---|---|
| **A. Local + scripts propios + export a Premiere/Resolve** | FFmpeg, Whisper, scripts Python; Claude decide y renderiza | **Elegido por el usuario.** Gratis, privado, control total, retocable |
| B. Servicio en la nube (VideoDB/ManyMotions) | Subir y editar con su API | Descartado: créditos, subida lenta, MP4 cerrado |
| C. Edición por código (Remotion) | Composición programática | Descartado como base; no monta material grabado |

## 8. Diseño

### 8.1 Estructura

```
EstudioVideo\                         ← repo clonado de GitHub, se abre en VS Code
├── CLAUDE.md                         ← reglas de editor profesional + flujo
├── .claude\settings.json             ← permisos del pipeline sin preguntar
├── .claude\skills\                   ← skills propias (8.6)
├── herramientas\                     ← scripts Python
├── instalar.ps1 / comprobar.ps1
├── config.json                       ← ruta de Proyectos, entregables por defecto
├── Marca\                            ← identidad (una vez para todas las piezas)
│   ├── logo.png                      ← con transparencia
│   ├── cortinilla_vertical.mp4
│   ├── cortinilla_horizontal.mp4
│   ├── fuentes\*.ttf
│   └── marca.json                    ← colores, posición del logo, estilo subtítulos
└── Proyectos\                        ← fuera de git
    └── 2026-12-anuncio-verano\
        ├── bruto\                    ← material (solo lectura)
        ├── guion.txt|.docx|.pdf      ← obligatorio
        ├── locucion\                 ← opcional: voz en off grabada aparte
        ├── musica\                   ← opcional
        ├── notas.txt                 ← opcional: indicaciones / entregables
        ├── entregables\              ← lo deja Claude
        │   ├── 60s_9x16.mp4
        │   ├── 60s_4x5.mp4
        │   ├── 60s_16x9.mp4
        │   ├── 30s_9x16.mp4 …
        │   ├── subtitulos.srt
        │   ├── proyecto_premiere.xml
        │   └── proyecto_resolve.fcpxml
        ├── INFORME.md
        └── _trabajo\                 ← intermedios
```

### 8.2 Entregables por defecto (decisión mía, configurable)

- Formatos: **9:16** (Reels/TikTok/Stories), **4:5** (feed Meta), **16:9**.
  9:16 sale de la cámara vertical; 16:9 de la horizontal; 4:5 recortando la
  vertical (o la horizontal si no hay vertical). Si solo existe una cámara,
  los formatos que faltan se reencuadran desde la que haya.
- Duraciones: **versión completa (≤60 s)** y **versión de 30 s**. La de 30 s
  conserva el gancho inicial, el mensaje clave y la cortinilla.
- `notas.txt` o `config.json` pueden cambiar la lista (p. ej. añadir 15 s).
- 1080×1920 / 1080×1350 / 1920×1080, H.264 + AAC, 30 fps (o los del material
  si son 25), audio a −14 LUFS.

### 8.3 Herramientas (`instalar.ps1`, vía winget + pip)

FFmpeg/ffprobe · Python 3.11+ · **faster-whisper** (tiempos por palabra,
español) · PySceneDetect · **OpenTimelineIO** (FCP7 XML para Premiere, FCPXML
para Resolve) · librerías de sincronización por audio (correlación con
numpy/scipy) · lectura de .docx/.pdf para guiones. Subtítulos quemados con
FFmpeg + ASS (estilo palabra a palabra con resaltado, fuentes de `Marca\`).

### 8.4 Pipeline por carpeta

1. **Inventario**: ffprobe de cada archivo; clasifica cámara (vertical/
   horizontal por proporción), toma, escena; normaliza VFR → CFR; proxies.
   Nombres de archivo: Claude interpreta el patrón del equipo (escena/toma);
   si no lo entiende, empareja por contenido (transcripción ↔ guion) y lo
   anota en el informe.
2. **Sincronización de cámaras**: empareja la toma vertical y la horizontal de
   la misma escena/toma y calcula el desfase por correlación de audio.
3. **Análisis**: transcripción por palabra, cambios de plano, silencios,
   niveles, fotogramas clave para que Claude los mire. Voz en off: de
   `locucion\` si existe; si no, del archivo de video que el guion o el
   contenido identifique como locución.
4. **Guion**: Claude lo lee y lo convierte en lista de escenas (texto
   hablado/locución, descripción de imagen, duración orientativa).
5. **Montaje** (`_trabajo\montaje.json`, en tiempos de la cámara de
   referencia): por escena, elige la mejor toma (texto correcto, dicción,
   encuadre, foco, ruido); para escenas con voz en off, coloca la locución
   como pista principal y cubre con planos según el guion; música si hay.
   Reglas: gancho fuerte en los primeros 2–3 s, no cortar a mitad de palabra,
   fundidos cortos de audio, ritmo de redes.
   Versión de 30 s: montaje derivado que respeta el guion priorizando gancho,
   mensaje y llamada a la acción.
6. **Render** de cada formato × duración: aplica desfases por cámara,
   reencuadre si hace falta, subtítulos palabra a palabra (zona segura), logo,
   cortinilla final, normalización de audio. Exporta `.srt` y proyectos
   Premiere/Resolve con los cortes, pista de diálogo/locución y música.
7. **Revisión**: fotogramas alrededor de cada corte y de subtítulos en cada
   formato; re-transcribe el final y compara con el guion; comprueba volumen,
   duración, logo y cortinilla. Si falla → vuelve a 5. Máx. 3 iteraciones; si
   sigue fallando, entrega en `entregables\REVISAR\` y lo explica en el informe.
8. **Informe** (`INFORME.md`): tomas elegidas y por qué, entregables, dudas
   (p. ej. "escena 4: solo una toma, con ruido").

### 8.5 Estados de una carpeta

- **Pendiente**: tiene `bruto\` y `guion` y no tiene `entregables\`.
- **Hecha**: `entregables\` con todo aprobado en revisión.
- **Revisar**: existe `entregables\REVISAR\`; no se reprocesa sola.
- **Re-editar**: el usuario lo pide; Claude mueve la versión anterior a
  `entregables_v1\` antes de rehacer.
- Proceso **reanudable**: cada paso guarda resultado en `_trabajo\`; si la
  sesión se corta, retoma sin repetir transcripciones. Con mucho material,
  análisis por clip con subagentes.

### 8.6 Skills y reglas

- `editar-todo` — procesa todas las carpetas pendientes.
- `editar-pieza` — pipeline completo de una carpeta.
- `criterios-montaje` — criterios profesionales para anuncios/orgánico/
  testimonios en redes (gancho, ritmo, elección de toma, voz en off + cobertura,
  versión corta).
- `revisar-final` — checklist de control de calidad.
- `nueva-pieza` — crea la estructura de carpeta para una pieza nueva.
- `CLAUDE.md` fija los anti-objetivos y el orden del flujo.

### 8.7 Cómo se lanza

En VS Code con Claude Code, abrir `EstudioVideo` y escribir "edita todo"
(o `/editar-todo`).

## 9. A criterio del constructor

- Organización de scripts, formato de JSON, parámetros finos.
- Estilo exacto de subtítulos por defecto (tamaño, resaltado) dentro de
  `marca.json`, con valores iniciales razonables editables por el equipo.
- Pruebas: desarrollo en Linux con videos sintéticos (dos "cámaras" con el
  mismo audio desfasado, guion de ejemplo); código multiplataforma (pathlib);
  `.ps1` revisados sin poder ejecutarse en Windows. Afinado final con material
  real del equipo.

## 10. Entrega

Repositorio en **GitHub**. En el PC Windows: clonar, ejecutar `instalar.ps1`,
copiar los archivos de marca a `Marca\`, abrir en VS Code con Claude Code.
`Proyectos\` está en `.gitignore`. README en español con estos pasos.

## 11. Decisiones tomadas por mí (revisar)

- Entregables por defecto: 9:16 + 4:5 + 16:9, en versión completa y de 30 s.
- Carpeta `Marca\` común a todas las piezas.
- Guion obligatorio para que una carpeta se procese.
- Si una carpeta no pasa la revisión, va a `REVISAR\` en vez de entregarse.
