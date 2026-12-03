# Estudio de vídeo con Claude

Un espacio de trabajo donde dejáis el material grabado y el guion de cada pieza, y
**Claude la edita sola**: elige las mejores tomas, monta la versión completa (hasta
60 s) y la de 30 s, pone subtítulos palabra a palabra, logo y cortinilla, revisa el
resultado y deja los vídeos listos para Meta y TikTok en 9:16, 4:5 y 16:9.

Todo funciona en vuestro PC. **Los vídeos nunca se suben a internet ni a GitHub.**

---

## 1. Qué necesitas

- Un PC con **Windows 10 u 11** (mejor con 16 GB de RAM; una tarjeta NVIDIA acelera la
  transcripción, pero no es necesaria).
- **Git** para descargar el estudio: <https://git-scm.com/download/win> (instalar con
  las opciones por defecto).
- **Visual Studio Code**: <https://code.visualstudio.com/> con la extensión
  **Claude Code** (en VS Code: icono de extensiones → buscar "Claude Code" → Instalar)
  y vuestra cuenta de Claude.
- **Internet solo durante la instalación** (descarga FFmpeg, Python y el modelo de
  transcripción). Después, la edición funciona sin conexión salvo para hablar con
  Claude.

## 2. Instalación (una sola vez por PC)

1. Abre **PowerShell** (menú Inicio → escribe "PowerShell").
2. Ve a la carpeta donde quieras el estudio y descárgalo (cambia la dirección por la
   del repositorio del equipo):

   ```powershell
   cd $HOME\Documents
   git clone <dirección-del-repositorio> EstudioVideo
   cd EstudioVideo
   ```

3. Permite ejecutar el instalador en esta ventana y ejecútalo:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\instalar.ps1
   ```

   Instala FFmpeg y Python si faltan, los paquetes necesarios y el modelo de
   transcripción (varios cientos de MB). Tarda unos minutos. Si algo falla, el mensaje
   explica qué hacer; se puede repetir sin problema. Al final muestra una lista con ✔ y
   ✘: es normal que falten los archivos de marca si aún no los has copiado (paso 3).

## 3. Archivos de marca (una sola vez)

Copia en la carpeta **`Marca\`** del estudio:

| Archivo | Qué es |
|---|---|
| `logo.png` | Logo con **fondo transparente** (PNG, unos 1000 px de ancho). |
| `cortinilla_vertical.mp4` | Cierre de marca vertical, 1080×1920, 2–4 s, con o sin audio. |
| `cortinilla_horizontal.mp4` | Cierre de marca horizontal, 1920×1080, misma duración. |
| `fuentes\TuFuente.ttf` | La tipografía de la marca para los subtítulos. |

Los colores, la posición del logo y el estilo de los subtítulos se cambian en
`Marca\marca.json`. Todo está explicado en [`Marca/README.md`](Marca/README.md).

Para comprobar que todo está bien: `.\comprobar.ps1` (todo con ✔).

## 4. Abrir el estudio

En VS Code: **Archivo → Abrir carpeta…** → la carpeta `EstudioVideo`. Abre el panel de
Claude Code y escribe ahí.

## 5. Crear una pieza

Pide a Claude **"crea una pieza nueva llamada 2026-12-anuncio-verano"**, o en
PowerShell:

```powershell
.\estudio.cmd nueva-pieza 2026-12-anuncio-verano
```

Se crea `Proyectos\2026-12-anuncio-verano\` con esto (la carpeta `Proyectos\` debe
quedarse dentro de la carpeta del estudio: así Claude tiene permiso para trabajar en
ella y no puede tocar el material original):

| Dentro de la pieza | Qué poner |
|---|---|
| `bruto\` | Todos los vídeos grabados, sin editar. |
| `guion.txt` | El guion (obligatorio). También vale Word o PDF, y cualquier nombre que empiece por «guion» (`Guión anuncio v3.docx`). Si hay varios, se usa `guion.txt`/`guion.docx`… exacto o, si no, el primero por orden alfabético (deja solo uno). El `guion.txt` de ejemplo que crea `nueva-pieza` se ignora mientras no lo rellenes. En Word, el guion puede ir en párrafos o en una tabla a dos columnas (AUDIO / VIDEO). |
| `locucion\` | Opcional: la voz en off grabada aparte (wav, mp3, m4a…). |
| `musica\` | Opcional: música con derechos que se pueda usar. |
| `notas.txt` | Opcional: tono, cliente, qué destacar, música, y qué entregables queréis. |

### Nombres de los vídeos

Cada archivo debe llevar la **escena** y la **toma**, y mejor también la cámara:

- `E03_T02_H.mp4` → escena 3, toma 2, cámara **h**orizontal
- `E03_T02_V.mp4` → escena 3, toma 2, cámara **v**ertical

Vale cualquier forma que tenga escena y toma (`Escena3_Toma2.mov`, `esc3 take2.mp4`,
`3_2.mp4`…). La orientación (vertical u horizontal) se detecta sola. Si grabáis con una
sola cámara también funciona: los demás formatos se reencuadran.

### El guion

Cada escena empieza con una línea `ESCENA` y su número; debajo, lo que se dice. Si una
escena es voz en off, indicadlo y describid los planos que queréis ver:

```text
ESCENA 1 – Gancho
¿Sabías que el 80 % de la gente se protege mal del sol?

ESCENA 2 – Producto
VOZ EN OFF: Nuevo SolPlus, protección 50 que no deja la piel blanca.
Imagen: el bote sobre la toalla, detalle de la textura, alguien aplicándolo.

ESCENA 3 – Cierre
Pídelo hoy en solplus.es
```

Evita empezar otras líneas del texto con "Escena 4…" (se confundiría con una cabecera).

### Entregables distintos para una pieza

En `notas.txt`, quita el `#` de la línea de entregables y déjala como quieras, por
ejemplo: `entregables: 9x16, 4x5 | completa, 30s, 15s` (formatos | versiones).

## 6. Editar

En el panel de Claude Code escribe:

- **"edita todo"** → edita todas las piezas pendientes (y retoma las que quedaron a
  medias), una tras otra.
- **"edita 2026-12-anuncio-verano"** → solo esa pieza.

Claude trabaja solo; según la cantidad de material puede tardar de unos minutos a más
de una hora por pieza (la primera vez transcribe todo el material). Puedes seguir
usando el PC mientras tanto. Si se corta, vuelve a pedirlo: retoma sin repetir lo ya
hecho.

## 7. Resultado

En la carpeta de la pieza:

- `entregables\completa_9x16.mp4`, `completa_4x5.mp4`, `completa_16x9.mp4`,
  `30s_9x16.mp4`, `30s_4x5.mp4`, `30s_16x9.mp4` → **listos para publicar**.
- `entregables\completa.srt`, `30s.srt` → subtítulos en texto (por si la plataforma
  los pide aparte).
- `entregables\*_premiere_*.xml` y `*_resolve_*.fcpxml` → proyectos para retocar en
  Premiere o DaVinci Resolve (ver limitaciones).
- `INFORME.md` → qué tomas eligió Claude y por qué, la duración de cada versión y
  avisos o dudas para el equipo. **Léelo siempre.**

### Si aparece `entregables\REVISAR\`

Significa que Claude no consiguió dejar la pieza perfecta tras 3 intentos (por ejemplo,
un subtítulo tapado o una toma con el foco perdido). Los vídeos están dentro de
`REVISAR\` y el `INFORME.md` explica qué falla. Mira los vídeos: a veces es un detalle
aceptable; si no, corrige lo que dice el informe (otra toma, otro archivo de marca…) y
pide una re-edición.

## 8. Volver a editar una pieza

Escribe **"reedita 2026-12-anuncio-verano"** y di qué quieres cambiar ("que empiece por
la frase del precio", "la versión de 30 s sin música"…). Los entregables anteriores se
guardan en `entregables_v1\` (luego `_v2`, …) y no se pierden.

## 9. Actualizar el estudio

Cuando el equipo publique mejoras del estudio, en PowerShell, en la carpeta del estudio:

```powershell
git pull
Set-ExecutionPolicy -Scope Process Bypass
.\instalar.ps1
```

Tus piezas (`Proyectos\`) y los archivos de `Marca\` no se tocan. Si el PC tiene GPU
NVIDIA, el instalador guarda su ajuste en `config.json` como cambio local; si `git pull`
se queja de `config.json`, ejecuta antes
`git update-index --no-skip-worktree config.json` y `git checkout config.json`, haz
`git pull` y vuelve a ejecutar `.\instalar.ps1` (lo ajusta de nuevo).

## 10. Limitaciones

- Los proyectos de Premiere/Resolve contienen los **cortes y el audio** (diálogo,
  locución y música), pero **no** los subtítulos quemados, el logo ni la cortinilla.
  Para retocar, importa también el `.srt`.
- Claude no genera imágenes, voces ni música, ni busca música: usa solo lo que dejéis
  en la carpeta.
- No publica en Meta/TikTok: los vídeos se suben a mano.
- Tras la instalación no se descarga nada más.
- `Proyectos\` y los archivos de `Marca\` **no se suben nunca a GitHub** (están
  excluidos en `.gitignore`).

## 11. Problemas frecuentes

- **"No está instalado el entorno"** o falta FFmpeg/Whisper → en PowerShell, en la
  carpeta del estudio: `Set-ExecutionPolicy -Scope Process Bypass` y `.\instalar.ps1`.
- **Faltan las cortinillas / el logo** → copia los archivos en `Marca\` con esos
  nombres exactos y ejecuta `.\comprobar.ps1`.
- **"Queda poco espacio en el disco"** → el estudio necesita unas 3 veces el tamaño del
  material en bruto libre (copias de trabajo y renders). Libera espacio o borra la
  carpeta `_trabajo\` de piezas ya entregadas (se puede regenerar).
- **Vídeos de iPhone con colores lavados** → son vídeos HDR; `.\comprobar.ps1` indica si
  tu FFmpeg puede convertirlos (zscale). Si no, vuelve a ejecutar `.\instalar.ps1`.
- **Un vídeo no se usa** → revisa que su nombre tenga escena y toma; el `INFORME.md`
  lista los archivos que no se pudieron clasificar.
- **Comandos útiles** (PowerShell, en la carpeta del estudio):
  - `.\estudio.cmd estado` → lista las piezas y su estado (`pendiente`, `en_curso` = a
    medias, `hecha`, `revisar` = necesita una persona, `sin_material`, `sin_guion`).
  - `.\estudio.cmd comprobar` → comprueba la instalación y la marca.
