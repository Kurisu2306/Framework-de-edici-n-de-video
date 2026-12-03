---
name: editar-pieza
description: Pipeline completo para editar una pieza de Proyectos/ de principio a fin (preparar, elegir tomas, escribir montaje.json, validar, render, revisar, cerrar e INFORME.md). Úsala cuando pidan "edita <pieza>", "reedita <pieza>" o desde editar-todo para cada pieza pendiente.
---

# Editar una pieza

Comandos desde la raíz del repo: `./estudio <comando> "<pieza>"` en Bash
(`.\estudio.cmd <comando> "<pieza>"` en PowerShell). `<pieza>` = nombre de la carpeta en
`Proyectos/`. Rutas abajo relativas a `Proyectos/<pieza>/`.

Si es una **re-edición** ("reedita <pieza>"): lee el `INFORME.md` anterior y los
comentarios del equipo, ejecuta `./estudio reeditar "<pieza>"` (guarda los entregables
anteriores en `entregables_vN/` y conserva el análisis) y sigue desde el paso 1.

## 0. Indicaciones del equipo

Lee `notas.txt` si existe, **antes de nada**:
- `entregables: 9x16, 4x5 | completa, 30s, 15s` → formatos (antes de `|`) y versiones
  (después). Escribe en `montaje.json` exactamente esas versiones. Sin esa línea:
  versiones `completa` y `30s`, formatos 9x16, 4x5 y 16x9.
- El texto libre (tono, público, qué destacar, música a usar o evitar, frase de cierre…)
  manda sobre los criterios por defecto. Si una indicación es imposible con el material,
  hazlo lo mejor posible y explícalo en el informe.

## 1. Preparar

`./estudio preparar "<pieza>"`. Lee la salida: clips por escena, cámaras, desfases,
locuciones, música y **avisos** (archivos sin clasificar, tomas duplicadas). Si falla por
falta de FFmpeg/Whisper/entorno, para y dile al equipo que ejecute `.\instalar.ps1`.

Archivos sin clasificar: **no los renombres** (están en `bruto/`, solo lectura). Si son
necesarios para la pieza, para y pide al equipo que los renombre con escena y toma (p. ej.
`E03_T02_H.mp4`), o que te autorice a añadir su patrón de nombres a `patrones_nombre` de
`config.json` (expresión regular con grupos `(?P<escena>…)` y `(?P<toma>…)`); después
repite `preparar`. Si no hacen falta, sigue y anótalo en el informe.

Sesión interrumpida: si ya existe `_trabajo/montaje.json` (y quizá entregables) de una
sesión anterior, revísalo con los mismos criterios y continúa desde el paso que falte;
`preparar` no repite el trabajo ya hecho.

## 2. Entender el material (no te saltes nada)

1. `_trabajo/guion.json`: escenas `{numero, titulo, texto}`. Distingue en cada escena el
   **texto hablado a cámara**, la **voz en off / locución** (VOZ EN OFF, VO, OFF,
   LOCUCIÓN…) y la **descripción de imagen** (planos que pide: producto, detalle,
   ambiente…).
2. `_trabajo/inventario.json`: clips (`id` = `E01_T02`), cámaras (`horizontal`,
   `vertical`), duraciones, cámara de `referencia`, locuciones y música.
3. `_trabajo/analisis/<clip>.json` (y `locucion_<archivo>.json`, p. ej. `locucion_vo_wav.json` para `locucion/vo.wav`): `palabras` con
   `inicio`/`fin`/`prob`, `texto`, `silencios`, `planos`, `fotogramas` (`t`, `ruta`
   relativa a la pieza). Los tiempos son de la cámara de referencia.
4. **Mira los fotogramas** (`_trabajo/fotogramas/<clip>/t_*.jpg`, abre los JPG con Read)
   de cada toma candidata: foco, encuadre, ojos, gestos, fondo, producto visible. Con
   mucho material, mira al menos los de las tomas que compiten por cada escena.

## 3. Decidir el montaje

Aplica la skill **criterios-montaje**. Por escena: elige la toma (texto fiel > dicción >
energía > encuadre/foco > ruido) y sus puntos de entrada/salida en silencios entre
palabras. Decide el orden según el tipo de pieza (anuncio, orgánico, testimonio).

- **Dos cámaras**: el clip `E01_T02` es uno solo para ambas cámaras. Decide una vez, en
  tiempo de referencia; la CLI saca 9:16 de la vertical, 16:9 de la horizontal y 4:5
  recortando la vertical, ya sincronizadas. Si solo hay una cámara, los demás formatos
  se reencuadran desde el centro: comprueba en los fotogramas que el sujeto queda dentro.
- **Voz en off** (escena marcada como VOZ EN OFF / locución): la voz va en `locucion`
  (`"locucion/vo.wav"` o `"clip:E05_T01"` si está grabada dentro de un vídeo) y la imagen
  son cortes con `"audio": false` que siguen la descripción visual de la escena,
  cambiando de plano cada 1,5–3 s. Usa los `palabras` del análisis de la locución para
  colocar cada tramo (`entrada`/`salida` en el archivo, `en` en la línea de tiempo).
- **Música** (si hay en `musica/` y encaja con las notas): `"musica": {"archivo":
  "musica/<archivo>", "volumen_db": -20}` (entre -18 y -24 con voz). Se repite en bucle
  y baja sola bajo la voz.
- **Versión 30 s**: montaje propio dentro del mismo archivo: gancho + mensaje clave +
  llamada a la acción. No es la completa recortada al final.

## 4. Escribir `_trabajo/montaje.json`

```json
{
  "version": 1,
  "versiones": {
    "completa": {
      "cortes": [
        {"clip": "E01_T02", "entrada": 0.42, "salida": 3.90, "audio": true,
         "motivo": "Gancho: toma 2, texto exacto y más energía que la 1"},
        {"clip": "E04_T01", "entrada": 0.80, "salida": 2.60, "audio": false,
         "motivo": "Detalle de producto pedido en la escena 4, bajo la locución"}
      ],
      "locucion": [
        {"archivo": "locucion/vo.wav", "entrada": 0.10, "salida": 1.85, "en": 3.48}
      ],
      "musica": null
    },
    "30s": {
      "cortes": [
        {"clip": "E01_T02", "entrada": 0.42, "salida": 3.90, "audio": true,
         "motivo": "Mismo gancho que la completa"}
      ],
      "locucion": [],
      "musica": null
    }
  }
}
```

- `motivo` **obligatorio en cada corte**: por qué esa toma y ese tramo. Lo usarás en el
  informe.
- `entrada < salida`, dentro de la duración del clip; corta en silencios, nunca dentro
  de una palabra (la CLI ajusta unos milisegundos, pero no arregla un mal corte).
- Duración de la versión = suma de los cortes + cortinilla ≤ límite (60 s completa,
  30 s la de 30, N s la de `Ns`). `validar` muestra los totales.
- Cada tramo de locución debe terminar dentro de la duración de su versión.

## 5. Validar

`./estudio validar "<pieza>"`. Si lista errores, corrígelos en `montaje.json` y repite
hasta ver **"Montaje válido"** con la duración de cada versión.

## 6. Render y subtítulos

1. `./estudio render "<pieza>"`. Genera en `entregables/` `<version>_<formato>.mp4`
   (`completa_9x16.mp4`, `30s_4x5.mp4`…), `<version>.srt` y los proyectos
   `<version>_premiere_<orientación>.xml` y `<version>_resolve_<orientación>.fcpxml`.
2. Abre `_trabajo/subtitulos_<version>.json` (lista de palabras `{texto, inicio, fin}`)
   y compáralo con el guion: ortografía, tildes, **nombres de marca y producto** como en
   el guion, cifras, mayúsculas. Corrige solo `texto` (una entrada por palabra; no toques
   los tiempos salvo un desfase evidente). Si corriges algo, vuelve a ejecutar
   `./estudio render "<pieza>"` para quemar los subtítulos corregidos.
   - Tus correcciones se conservan mientras el archivo sea más nuevo que `montaje.json`.
     **Si después cambias `montaje.json`, los subtítulos se regeneran** desde la
     transcripción y tienes que volver a corregirlos.

## 7. Revisar (máx. 3 iteraciones)

`./estudio revisar "<pieza>"`. Imprime "Iteración n de 3", los problemas por
entregable y las **hojas de contacto a mirar** (una por entregable:
`_trabajo/revision/<entregable>/hoja_1.jpg`; cada miniatura lleva su segundo y si es un
corte, un subtítulo o la cortinilla).

- **Abre todas las hojas** con Read y repásalas con la checklist de la skill
  **revisar-final**.
- Código 2 o problema visual → corrige la causa (`montaje.json`, subtítulos) y repite
  `validar` → `render` → `revisar`. Cada `revisar` gasta una iteración.
- Código 0 y hojas de contacto correctas → paso 8 con `--ok`.
- Tras la iteración 3 con problemas → paso 8 con `--revisar`. No sigas iterando.

## 8. Cerrar

- `./estudio cerrar "<pieza>" --ok`: todo correcto y revisado por ti. Solo funciona si
  el último `revisar` (posterior al último `render`) dio código 0; si no, la CLI da
  error y la pieza sigue `en_curso`.
- `./estudio cerrar "<pieza>" --revisar`: mueve los entregables a `entregables/REVISAR/`
  para que una persona los mire. Explica el motivo en el informe.

## 9. INFORME.md

Escribe `Proyectos/<pieza>/INFORME.md` con esta plantilla (en español, para el equipo de
marketing, sin jerga):

```markdown
# Informe – <pieza>

**Estado:** Hecha | REVISAR (motivo en una línea)
**Fecha:** <fecha>

## Duración por versión
| Versión | Duración (con cortinilla) | Formatos |
|---|---|---|
| completa | 52,3 s | 9x16, 4x5, 16x9 |
| 30s | 29,1 s | 9x16, 4x5, 16x9 |

## Tomas elegidas
| Escena | Toma | Motivo |
|---|---|---|
| 1 | E01_T02 | Texto exacto y más energía; la T01 tiene un tropiezo en "verano". |
| 3 (voz en off) | E03_T01, E03_T03 | Planos de producto que pide el guion. |

## Estructura
- Completa: gancho (escena 2) → problema → producto → beneficio → llamada a la acción.
- 30 s: gancho → mensaje clave → llamada a la acción.

## Entregables
- entregables/completa_9x16.mp4 … (lista real)
- Subtítulos: completa.srt, 30s.srt
- Proyectos editables: completa_premiere_vertical.xml, completa_resolve_vertical.fcpxml…
  (llevan cortes y audio; no llevan subtítulos, logo ni cortinilla)

## Revisión
- Iteraciones: 2. Corregido: <qué y por qué>.

## Avisos y dudas para el equipo
- Escena 4: solo una toma y con ruido de fondo.
- <archivos sin clasificar, indicaciones de notas.txt que no se pudieron cumplir…>
```
