---
name: nueva-pieza
description: Crea la carpeta de una pieza nueva en Proyectos/ con sus subcarpetas y plantillas, y explica al equipo qué poner en cada sitio. Úsala cuando pidan "crea una pieza nueva llamada X", "nueva pieza" o "prepara la carpeta para X".
---

# Nueva pieza

1. Ejecuta `./estudio nueva-pieza "<nombre>"` (PowerShell: `.\estudio.cmd nueva-pieza "<nombre>"`).
   - Nombre sin `/ \ : * ? " < > |`. Sugiere un formato que ordene bien:
     `2026-12-anuncio-verano`.
   - Si dice que ya existe, pregunta si quieren otro nombre o editar la existente.
2. Explica al equipo, en lenguaje sencillo, qué poner en `Proyectos/<nombre>/`:

- **`bruto/`** – todos los vídeos grabados, sin editar. Nombre con escena y toma, y la
  cámara al final: `E03_T02_H.mp4` (escena 3, toma 2, cámara horizontal) y
  `E03_T02_V.mp4` (la vertical de la misma toma). Vale cualquier patrón que tenga escena
  y toma (`Escena3_Toma2`, `3_2`…); la orientación se detecta sola. Una sola cámara
  también vale.
- **`guion.txt`** (o `guion.docx` / `guion.pdf`) – obligatorio. Cada escena empieza con
  una línea `ESCENA 1`, `ESCENA 2`… (se puede añadir un título: `ESCENA 2 – Producto`).
  Debajo, lo que se dice. Si es voz en off, indicarlo (`VOZ EN OFF:`) y describir los
  planos que se quieren ver. No empezar otras líneas del texto con "Escena N".
  Si dejan su propio guion (Word/PDF), la plantilla `guion.txt` sin rellenar se ignora sola.
- **`locucion/`** – opcional: la voz en off grabada aparte (wav, mp3, m4a…).
- **`musica/`** – opcional: la música que se pueda usar (con derechos).
- **`notas.txt`** – opcional: tono, cliente, qué destacar, música. Para cambiar los
  entregables, quitar el `#` de la línea `entregables:` (p. ej.
  `entregables: 9x16, 4x5 | completa, 30s, 15s`).

3. Diles que, cuando esté todo, escriban **"edita <nombre>"** o **"edita todo"**. No
   empieces a editar hasta que lo pidan.
