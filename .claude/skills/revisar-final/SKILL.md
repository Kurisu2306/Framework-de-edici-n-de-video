---
name: revisar-final
description: Checklist de control de calidad de los entregables renderizados (subtítulos, logo, cortinilla, cortes, audio, texto frente al guion) y cómo corregir lo que falle. Úsala después de cada «revisar» y siempre antes de «cerrar» una pieza.
---

# Revisión final

La CLI comprueba lo medible; tú compruebas lo que hay que **ver**. Una pieza no se
cierra con `--ok` sin haber mirado las hojas de contacto.

## 1. Ejecutar

`./estudio revisar "<pieza>"` (PowerShell: `.\estudio.cmd revisar "<pieza>"`).

- Código 0: la CLI no ve problemas. Código 2: hay problemas (listados por entregable).
- "Iteración n de 3": cada `revisar` gasta una.
- Detalle completo en `_trabajo/revision.json` (`lufs`, `true_peak`,
  `similitud_guion`, `duracion`, `problemas`, `tiempos`, `hojas`).
- **Una hoja de contacto por entregable**: `_trabajo/revision/<version>_<formato>/hoja_1.jpg`
  (hasta 24 miniaturas por hoja; si hay más, `hoja_2.jpg`…). Cada miniatura lleva abajo
  su segundo y qué es: `corte` (±0,2 s alrededor de cada corte), `sub` (mitad de cada
  grupo de subtítulos) o `cortinilla` (su inicio).
- Los subtítulos son iguales en todos los formatos de una versión, así que sus
  miniaturas (`sub`) solo salen en uno por versión (el 9x16 si existe). En los demás
  formatos mira cortes, encuadre, logo y cortinilla.

## 2. Checklist (mira las hojas con Read, de todos los formatos)

- [ ] **Subtítulos legibles**: tamaño suficiente, contraste con el fondo, palabra
      resaltada visible, sin cortes de línea raros.
- [ ] **Subtítulos no tapados**: ni por el logo ni pegados al borde inferior (en 9:16
      deben quedar por encima del cuarto inferior, donde está la interfaz de
      TikTok/Reels).
- [ ] **Texto = guion**: ortografía, tildes, nombres de marca/producto y cifras como en
      el guion.
- [ ] **Logo visible** en su esquina, sin tapar caras ni producto.
- [ ] **Cortinilla presente**: la miniatura `cortinilla` muestra el comienzo de la
      cortinilla (que aparece justo tras el último plano, sin negro ni corte raro).
- [ ] **Sin saltos**: sin fotogramas negros, congelados o de otra toma colándose en un
      corte; sin *jump cuts* involuntarios.
- [ ] **Encuadre**: en formatos reencuadrados, la persona o el producto quedan dentro.
- [ ] **Audio**: sin cortes bruscos ni palabras cortadas, volumen correcto (la CLI mide
      -14 LUFS y pico ≤ -1 dBTP), música por debajo de la voz.
- [ ] **Duración** dentro del límite de cada versión.

## 3. Cómo corregir

| Problema | Corrección |
|---|---|
| Palabra mal escrita en subtítulos | Edita `texto` en `_trabajo/subtitulos_<version>.json` y vuelve a `render`. |
| Subtítulos que se pisan con la voz o desfasados | Revisa los cortes y tramos de locución en `montaje.json` (palabras cortadas, `en` mal colocado). |
| "Lo hablado sigue el guion solo en un X %" | Has elegido tomas que se alejan del guion o tramos de más: cambia de toma o recorta. |
| "Hay un silencio de más de 1,5 s" | Recorta el silencio del corte o acerca el siguiente tramo de locución (`en`). |
| Duración por encima del límite | Quita frases secundarias o planos de cobertura (nunca gancho ni CTA). |
| Salto o fotograma negro en un corte | Mueve unos fotogramas la entrada/salida, o cambia de plano. |
| Sujeto fuera de cuadro en un formato | Usa otra toma con mejor encuadre o un plano más abierto. |
| Volumen fuera de rango | Normalmente lo arregla el render; si persiste, baja `volumen_db` de la música o revisa tramos solapados. |
| Falta logo o cortinilla | No es un problema de montaje: revisa `Marca/` (`./estudio comprobar`) y avisa al equipo. |

Después de corregir: `./estudio validar` → `./estudio render` → `./estudio revisar`.
Recuerda: si cambias `montaje.json`, las correcciones de subtítulos se pierden (se
regeneran); vuelve a revisarlos tras el render.

## 4. Decidir

- Todo bien (código 0 y checklist completa) → `./estudio cerrar "<pieza>" --ok`.
- Tras la iteración 3 con problemas, o un problema que no se puede arreglar con el
  material (foco perdido en la única toma, audio inservible) →
  `./estudio cerrar "<pieza>" --revisar` y explica en `INFORME.md` qué falla y qué
  necesitaría el equipo (otra toma, otro archivo de marca…).
