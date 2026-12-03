# Marca

Esta carpeta guarda la identidad de marca que se aplica a **todas** las piezas. Los
archivos de marca (logo, cortinillas, fuentes) son del equipo: se copian aquí en cada
PC y **no se suben a GitHub** (están excluidos en `.gitignore`). Solo este `README.md`
y `marca.json` forman parte del repositorio.

## Archivos que tenéis que poner

| Archivo | Qué es | Recomendaciones |
|---|---|---|
| `logo.png` | Logo que aparece durante todo el vídeo | PNG **con fondo transparente**, unos 800–1200 px de ancho. Se escala solo. |
| `cortinilla_vertical.mp4` | Cierre de marca para 9:16 y 4:5 | 1080×1920, 2–4 s, con o sin audio. En 4:5 se recorta el centro: deja el contenido importante en el centro. |
| `cortinilla_horizontal.mp4` | Cierre de marca para 16:9 | 1920×1080, misma duración que la vertical, con o sin audio. |
| `fuentes/*.ttf` o `*.otf` | Tipografía de los subtítulos | La fuente de la marca (por ejemplo `fuentes/Montserrat-Bold.ttf`). Si hay varias se usa la primera por orden alfabético. |

Las dos cortinillas son obligatorias. Cuentan dentro de la duración máxima: con una
cortinilla de 3 s, la versión de 30 s tiene 27 s de contenido. Cuanto más corta, más
tiempo queda para el mensaje.

Para comprobar que está todo: `.\comprobar.ps1` en PowerShell (o pide a Claude
"comprueba la instalación").

## `marca.json` (estilo)

Se puede editar con cualquier editor de texto. Valores:

| Clave | Por defecto | Qué hace |
|---|---|---|
| `logo` | `"logo.png"` | Nombre del archivo del logo dentro de `Marca/`. |
| `cortinillas` | `cortinilla_vertical.mp4` / `cortinilla_horizontal.mp4` | Nombres de las cortinillas. |
| `fuente_nombre` | `"DejaVu Sans"` | **Nombre de la familia** de la fuente tal como aparece al abrir el archivo .ttf en Windows (p. ej. `"Montserrat"`). Si no coincide con la fuente de `fuentes/`, se usará otra. |
| `color_texto` | `"#FFFFFF"` | Color de los subtítulos. |
| `color_resaltado` | `"#FFD400"` | Color de la palabra que se está diciendo. |
| `color_borde` | `"#000000"` | Contorno de las letras (legibilidad sobre cualquier fondo). |
| `tamano_relativo` | `0.055` | Tamaño de letra como fracción del ancho del vídeo. |
| `logo_posicion` | `"arriba_derecha"` | `arriba_derecha`, `arriba_izquierda`, `abajo_derecha` o `abajo_izquierda`. El logo nunca entra en las `zonas_seguras` (arriba la barra de TikTok/Reels, abajo sus botones y textos). |
| `logo_ancho_relativo` | `0.14` | Ancho del logo como fracción del ancho del vídeo. |
| `logo_margen_relativo` | `0.04` | Separación del logo respecto al borde. |
| `mayusculas` | `true` | `true`: subtítulos en MAYÚSCULAS. `false`: se respetan mayúsculas y minúsculas del texto. |
| `zonas_seguras` | 9x16: abajo 0.25, arriba 0.10 · 4x5: 0.15 / 0.08 · 16x9: 0.10 / 0.06 | Fracción de la altura que se deja libre (la interfaz de TikTok/Reels tapa la parte de abajo). Los subtítulos se colocan por encima de `abajo`. |

Opcional: `"fuente": "fuentes/MiFuente.ttf"` para elegir un archivo concreto de fuente.

El archivo debe seguir siendo JSON válido: comillas dobles, sin comentarios, sin coma
después del último elemento.
