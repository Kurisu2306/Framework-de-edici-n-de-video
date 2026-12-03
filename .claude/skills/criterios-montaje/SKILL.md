---
name: criterios-montaje
description: Criterios profesionales de montaje para anuncios, contenido orgánico y testimonios en Meta y TikTok (gancho, estructura, elección de toma, puntos de corte, voz en off con cobertura, ritmo, música y versión de 30 s). Úsala siempre antes de escribir o corregir un montaje.json.
---

# Criterios de montaje para redes

Objetivo: que la persona **no deslice** en los primeros segundos y que entienda **un solo
mensaje** antes de la cortinilla. Las indicaciones de `notas.txt` mandan sobre estos
criterios.

## 1. Principios

- **Gancho en 0–3 s.** El primer corte es la frase o imagen más fuerte: una pregunta,
  un problema reconocible, un resultado, una cifra, algo visualmente llamativo. Nada de
  presentaciones lentas, logos ni "hola, soy…" al principio. Si el guion empieza flojo
  y otra escena tiene una frase mucho más potente, puedes adelantarla (anótalo en el
  informe); respeta el orden del guion si la pieza es una narración que lo necesita.
- **Un mensaje por pieza.** Todo lo que no sirve a ese mensaje sobra. Si el material
  pasa del límite, quita repeticiones y frases secundarias, nunca el gancho ni la
  llamada a la acción.
- **Ritmo de redes.** Planos cortos (2–4 s de media en anuncios; algo más en
  testimonios), sin aire muerto: recorta silencios al principio y final de cada corte
  (deja 0,1–0,2 s de respiración). Un corte cada vez que cambia la idea o se alarga un
  plano estático.
- **Fidelidad al guion.** Lo dicho debe coincidir con el guion: la revisión automática
  exige que al menos el 85 % de lo hablado siga el guion.

## 2. Estructura según el tipo de pieza

- **Anuncio (pauta):** problema → producto → beneficio → llamada a la acción (CTA). El
  CTA es lo último antes de la cortinilla y se entiende sin sonido gracias a los
  subtítulos.
- **Orgánico:** gancho → desarrollo con una idea por plano → cierre (CTA suave o frase
  final memorable). Tono más natural; se permiten tomas menos "perfectas" si son más
  auténticas.
- **Testimonio:** la **frase más potente primero** (resultado o emoción), después el
  contexto (quién es, qué problema tenía), la experiencia y el cierre con
  recomendación. Respeta la voz de la persona: no montes frases que no dijo uniendo
  palabras sueltas.

## 3. Elegir la toma (por escena)

En este orden de prioridad:
1. **Texto fiel al guion** (compara `texto`/`palabras` del análisis con la escena).
2. **Dicción**: sin tropiezos, muletillas ni palabras con `prob` baja (posible
   pronunciación confusa).
3. **Energía**: intención, sonrisa, ritmo; la que "vende" más.
4. **Encuadre y foco** (mira los fotogramas): ojos nítidos, sujeto bien colocado,
   producto visible, sin cortes de cabeza, nada raro en el fondo.
5. **Ruido**: menos ruido de fondo, golpes o ecos.

Se puede combinar: la mejor frase de la toma 2 y el final de la toma 3, siempre que el
cambio no se note (mismo encuadre → mejor cubrirlo con otro plano o cambiar de escena).
Evita cortes de salto (*jump cuts*) entre dos tomas casi iguales salvo en orgánico
donde sea un estilo buscado.

## 4. Puntos de corte

- **Nunca a mitad de palabra.** Entra unos 0,1 s antes de la primera palabra y sal unos
  0,15 s después de la última, buscando `silencios` del análisis.
- Corta tras una frase completa, no en mitad de una idea.
- Evita entrar o salir en mitad de un gesto o parpadeo largo cuando lo veas en los
  fotogramas; usa los `planos` del análisis para no cortar justo antes de un cambio de
  plano.
- Los tiempos son de la cámara de referencia (los del análisis). Decide una vez: el
  mismo corte vale para vertical y horizontal.

## 5. Voz en off y cobertura

Cuando el guion marca una escena como VOZ EN OFF / locución:
- La voz va en `locucion` (archivo de `locucion/` o `"clip:<id>"` si está grabada dentro
  de un vídeo). Coloca cada frase con `en` en el segundo de la línea de tiempo donde
  debe sonar; sin pausas largas entre tramos (la revisión marca silencios > 1,5 s).
- La imagen son cortes con `"audio": false` que **siguen la descripción visual de la
  escena** (producto, uso, detalle, ambiente), **cambiando de plano cada 1,5–3 s**.
- Haz que lo que se ve ilustre lo que se dice en ese momento (habla del envase → plano
  del envase).
- La suma de los cortes de cobertura debe durar al menos hasta el final del último
  tramo de locución.
- No mezcles una toma con `"audio": true` (diálogo) debajo de la voz en off.

## 6. Música

Solo la que haya en `musica/` (nunca busques ni generes música). Úsala si las notas lo
piden o si la pieza es de voz en off / producto y la música ayuda; en testimonios, solo
muy baja o ninguna. `volumen_db` entre -18 y -24 cuando hay voz. Una misma música para
completa y 30 s.

## 7. Versión de 30 s (y otras cortas)

- **Gancho + mensaje clave + CTA.** Es un montaje propio, no la completa cortada al
  final.
- Usa el mismo gancho de la completa si funciona; elimina contexto secundario,
  repeticiones y la mitad de los planos de cobertura.
- El límite incluye la cortinilla: si la cortinilla dura 3 s, tienes 27 s de cortes.
- Para 15 s: gancho + una frase de beneficio + CTA.

## 8. Formatos

- La misma edición sirve para 9:16, 4:5 y 16:9. En 9:16 los subtítulos van por encima
  de la zona de la interfaz de TikTok/Reels: evita planos donde lo importante esté en
  el tercio inferior.
- Si una toma solo existe en horizontal, en 9:16 se recorta el centro (y al revés):
  comprueba en los fotogramas que la persona o el producto quedan dentro.

## 9. Antes de escribir montaje.json

- [ ] Gancho en los 3 primeros segundos.
- [ ] Un único mensaje claro y CTA al final (anuncios).
- [ ] Cada corte tiene `motivo`.
- [ ] Sin cortes dentro de palabras ni silencios largos.
- [ ] Voz en off cubierta con planos de 1,5–3 s según el guion.
- [ ] Versiones pedidas en `notas.txt` (o completa + 30s) y dentro de su duración.
