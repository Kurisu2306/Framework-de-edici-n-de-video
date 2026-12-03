---
name: editar-todo
description: Edita todas las piezas pendientes de Proyectos/ una tras otra y termina con un resumen del estado de cada una. Úsala cuando pidan "edita todo", "procesa todo", "edita las piezas pendientes" o /editar-todo.
---

# Editar todo

1. **Comprobar el entorno**: `./estudio comprobar` (PowerShell: `.\estudio.cmd comprobar`).
   Si dice que faltan elementos críticos, no sigas: explica al equipo qué falta. Si es
   el entorno (FFmpeg, paquetes, Whisper) → que ejecute `.\instalar.ps1` en PowerShell;
   si son archivos de `Marca/` → cuáles (ver `Marca/README.md`).
2. **Listar**: `./estudio estado`. Cada pieza aparece con su estado:
   - `pendiente` → se edita.
   - `hecha` / `revisar` → no se toca (solo se re-edita si lo piden). **Excepción**: si
     no tiene `INFORME.md`, quedó a medias (la sesión se cortó). Si está `hecha`,
     retómala con editar-pieza desde el paso 6 (revisar subtítulos y `revisar`), sin
     `reeditar`; si está en `revisar`, solo falta escribir su `INFORME.md`.
   - `sin_material` / `sin_guion` → no se puede editar; se menciona en el resumen con
     lo que falta (vídeos en `bruto/` o `guion.txt`/`.docx`/`.pdf`).
3. **Editar cada pieza pendiente con la skill editar-pieza**, completa (hasta
   `INFORME.md`) antes de pasar a la siguiente.
   - **En secuencia, una a una**: el render usa mucho procesador y hacerlo en paralelo
     es más lento y arriesgado.
   - Si el contexto se llena con mucho material, puedes usar subagentes solo para
     **leer y resumir** análisis y fotogramas de una pieza (tomas candidatas por
     escena con sus tiempos y calidad); las decisiones de montaje, el render, la
     revisión y el cierre los haces tú.
   - Si una pieza falla de forma que no puedes resolver (archivo corrupto, error de la
     CLI que se repite), anótalo, deja la pieza como está y sigue con la siguiente.
4. **Resumen final** para el equipo, en una tabla:

| Pieza | Estado | Entregables / qué revisar |
|---|---|---|
| Anuncio verano | Hecha | completa y 30s en 9x16, 4x5, 16x9 |
| Testimonio Ana | REVISAR | Subtítulo tapado en 4x5 tras 3 iteraciones (ver INFORME.md) |
| Orgánico receta | Sin guion | Falta guion.txt |

Termina indicando dónde está cada `INFORME.md` y que las piezas en REVISAR tienen sus
vídeos en `entregables/REVISAR/`.
