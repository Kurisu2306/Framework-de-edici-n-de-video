---
name: editar-todo
description: Edita todas las piezas pendientes de Proyectos/ una tras otra, cada una en su propio subagente (nunca en paralelo), y termina con un resumen del estado de cada una. Úsala cuando pidan "edita todo", "procesa todo", "edita las piezas pendientes" o /editar-todo.
---

# Editar todo

1. **Comprobar el entorno**: `./estudio comprobar` (PowerShell: `.\estudio.cmd comprobar`).
   Si dice que faltan elementos críticos, no sigas: explica al equipo qué falta. Si es
   el entorno (FFmpeg, paquetes, Whisper) → que ejecute `instalar.cmd` en la carpeta del estudio;
   si son archivos de `Marca/` → cuáles (ver `Marca/README.md`).
2. **Listar**: `./estudio estado`. Cada pieza aparece con su estado:
   - `pendiente` → se edita.
   - `en_curso` → quedó a medias (hay entregables pero nunca se cerró con `--ok`; la
     sesión se cortó o la revisión no se aprobó). Retómala con editar-pieza desde el
     paso 6 (revisar subtítulos, `render` si hace falta y `revisar`), sin `reeditar`.
   - `hecha` / `revisar` → no se toca (solo se re-edita si lo piden). **Excepción**: si
     no tiene `INFORME.md`, la sesión se cortó justo después de `cerrar`: solo falta
     escribir su `INFORME.md`.
   - `sin_material` / `sin_guion` → no se puede editar; se menciona en el resumen con
     lo que falta (vídeos en `bruto/` o `guion.txt`/`.docx`/`.pdf`).
3. **Un subagente por pieza, estrictamente de uno en uno.** Para cada pieza a editar,
   en orden, lanza **un** subagente y **espera a que termine** antes de lanzar el
   siguiente. **Nunca en paralelo**: el render usa todo el procesador.
   - Encargo del subagente (cópialo, cambiando el nombre):

     > Edita la pieza «<pieza>» de Proyectos/ de principio a fin siguiendo la skill
     > editar-pieza (y criterios-montaje y revisar-final), respetando CLAUDE.md. Termina
     > con `cerrar` y con `Proyectos/<pieza>/INFORME.md` escrito. Responde solo con una
     > línea: `<pieza> | Hecha o REVISAR o ERROR | entregables o motivo | ruta de INFORME.md`.

     (Para una pieza a medias, añade desde qué paso retomarla, según el punto 2.)
   - Tú no editas ni lees el material de las piezas: solo listas, lanzas los
     subagentes uno tras otro y recoges su línea de estado. Así cada pieza tiene todo
     el contexto para sí.
   - Si un subagente devuelve ERROR (archivo corrupto, error de la CLI que se repite),
     anótalo y sigue con la siguiente pieza.
4. **Resumen final** para el equipo, en una tabla construida con las líneas de los
   subagentes:

| Pieza | Estado | Entregables / qué revisar |
|---|---|---|
| Anuncio verano | Hecha | completa y 30s en 9x16, 4x5, 16x9 |
| Testimonio Ana | REVISAR | Subtítulo tapado en 4x5 tras 3 iteraciones (ver INFORME.md) |
| Orgánico receta | Sin guion | Falta guion.txt |

Termina indicando dónde está cada `INFORME.md` y que las piezas en REVISAR tienen sus
vídeos en `entregables/REVISAR/`.
