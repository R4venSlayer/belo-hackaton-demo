# Mándale: evaluación de diferenciación, mejoras e innovación

> Evaluación crítica del producto construido contra el brief del hackatón. No es una auditoría de
> código: es una auditoría de **por qué alguien elegiría esto**. Fecha: 2026-11-29.

## 0. Veredicto en una línea

**La ejecución está a nivel de producto; la tesis todavía no.** Mándale es una billetera de remesas
correcta con un muy buen explicador de estafas al lado. Son **dos productos**, no uno; y el que
diferencia (la seguridad) no está en el centro del que mueve el dinero (el envío).

Puntaje honesto, no de demo:

| Dimensión | Nota | Por qué |
|---|---:|---|
| Calidad de ejecución (UX, accesibilidad, PWA, tests, CI) | **8/10** | Offline, 49+17 pruebas, axe 0, CI, dispositivo, operación |
| Claridad del problema | **7/10** | El costo y la estafa son reales; el relato los conecta |
| Diferenciación real | **3/10** | Envío = categoría; Radar = pestaña aparte; pausa = patrón copiable |
| Defensibilidad | **2/10** | Reglas + UX; sin datos propios, red, licencia ni integración |
| Evidencia de impacto | **3/10** | 41 USD y 20,50 USD son datos de semilla, no un modelo |
| Encaje con Belo | **3/10** | Se afirma “Belo pone los rieles”, pero el producto no los usa ni los muestra |
| Legibilidad en 5 minutos | **6/10** | El “protegiste 800” es memorable; el resto se ve como trámite |

## 1. Qué construimos, dicho sin marketing

1. Una billetera PWA para enviar USD a Bolivia, Perú y Chile, con cotización, riesgo, pausa,
   parcial, comprobante y actividad.
2. Un **Radar** que analiza un mensaje pegado y devuelve señales, veredicto y qué hacer.
3. Un asistente que prepara un borrador de envío y responde consultas.
4. Un centro de dispositivos, modo offline, instalación, CI y un kit de presentación.

Nada de eso es falso. El problema es que **1 + 2 + 3 no forman una historia**: forman una lista.

## 2. Auditoría de las afirmaciones del pitch

| Afirmación | Qué hay de verdad | ¿Diferencia? | Por qué no alcanza |
|---|---|---|---|
| “Enviar es barato y rápido” | Cotización 0,50 USD vs referencia bancaria 21 USD / 2–3 días | **No** | Es la base de la categoría (Wise, Remitly, Belo). Además, la referencia es un supuesto del prototipo, no un dato del mercado |
| “Radar detecta estafas” | Reglas locales + LLM opcional; señales y “qué hacer” | **Parcial** | La utilidad es real, pero vive en una pestaña aparte. Es un explicador, no un motor de decisión del envío. Se puede copiar |
| “La pausa de seguridad” | 15 min, parcial, cancelar, “protegiste 800” | **Parcial** | Es el mejor momento de la demo, pero el disparador es genérico: contacto nuevo + monto + cuenta pegada + cambios de pestaña. Es una regla de fricción, no inteligencia de estafa |
| “La IA aconseja, no ejecuta” | El LLM explica; las reglas deciden | **No** | Es una postura de confianza, no una capacidad. El pitch dice “IA que se atreve a decir no”, pero quien dice no es una regla determinista |
| “Belo ya tiene licencia y corredores” | Está en el deck | **No, todavía** | El producto no muestra ni usa los rieles de Belo. La frase es una alianza imaginaria, no una ventaja demostrada |
| “PWA offline, CI, dispositivos” | Real y bien hecho | **No** | Es calidad de implementación. Suma a viabilidad, no a innovación |
| “Ahorras 41 USD al mes” | Semilla de demo | **No** | Sin supuestos ni modelo, el jurado lo lee como número inventado |

## 3. Lo que sí es genuinamente distinto (y hay que proteger)

1. **El momento de la decisión, no la pantalla.** “Protegiste 800 USD” es el pico emocional. Es la
   única frase que un jurado puede repetir al día siguiente. Todavía no está conectada al mensaje
   que originó la estafa.
2. **Explicabilidad.** Señales concretas, “qué hacer” y fuente (`local`/`gemini`), no un semáforo
   opaco. Es una buena base para una IA auditable.
3. **La IA no ejecuta.** En una categoría que empuja agentes que mueven dinero, esta restricción es
   una postura de confianza valiente. Pero necesita una capacidad que solo la IA aporte, no solo
   redactar el veredicto de una regla.
4. **Privacidad local.** El mensaje no se guarda y el respaldo no manda datos a un tercero. En
   LatAm esto puede ser un diferenciador real si se cuenta como producto, no como detalle técnico.
5. **Oficio.** Offline, accesibilidad, CI, operación. No es la innovación, pero hace que Belo pueda
   imaginarlo en producción.

## 4. Por qué el valor no se ve en “gran forma”

- **Dos productos, un solo pitch.** El jurado ve un escáner y una billetera. Tiene que unirlos
  mentalmente; el producto no lo hace por él.
- **Falta el antagonista.** “Falso reclutador” es un ejemplo genérico. “Mamá cambió de número” es
  una historia con una persona, un vínculo y una pérdida concreta.
- **El riesgo se siente como checklist.** Contacto nuevo, monto, cuenta pegada, pestañas. Son
  señales de fricción, no evidencia de una estafa. El “85” parece una fórmula.
- **La IA es decorativa.** El mensaje se analiza en Radar, pero no entra en la evaluación del envío.
  El motor de riesgo no usa el texto de la estafa; usa el mensaje de propósito y el comportamiento.
- **No hay foso.** Reglas, pausa y confianza de dispositivo se copian en una iteración. No hay datos
  propios, red de víctimas/reportes, integración con bancos ni licencia.
- **El impacto no tiene modelo.** Los 41 USD salen de la semilla. No hay supuestos, no hay pérdida
  evitada, no hay escala.
- **El encaje con Belo es una frase.** Belo ya mueve dinero y tiene los corredores. ¿Por qué no lo
  construye solo? La respuesta tiene que ser una capacidad que Belo no tiene: **la señal de estafa
  en el momento y el circuito de confianza**, no otra billetera.

## 5. Tres tesis posibles

### A. “El envío que se detiene” — recomendada

**Una frase:** *Mándale es la capa de confianza de Belo: el mensaje, el destinatario y la persona se
encuentran antes de que el dinero salga; si la historia no cierra, el envío no se mueve.*

- El mensaje es la entrada del envío, no una pestaña.
- El sistema extrae destinatario/monto, detecta la estafa y muestra el conflicto en la misma pantalla
  (“el número no es el de Mamá”, “la cuenta se creó hace 2 días”, “3 personas reportaron este
  número”).
- La pausa es la consecuencia; el “protegiste” es el cierre.
- El circuito de confianza (llamar a Mamá / pedir a un contacto de confianza) y el reporte posterior
  crean una razón para volver y, con datos, un foso.

**Demo:** Valeria recibe “Mamá, cambié de número”. Pega el mensaje. Mándale arma el borrador y
muestra el conflicto; pausa; Valeria llama a Mamá; no era ella; cancela; reporta el número;
“protegiste 800”. Después manda 200 a la Mamá real y ve el ahorro. **Una historia, un número.**

**Qué construir (mínimo):**
1. Un solo flujo: pegar mensaje → borrador + riesgo en la misma pantalla.
2. Verificación de destinatario: nombre/cuenta, antigüedad, reportes (proveedor simulado).
3. Señal de texto de estafa dentro de la evaluación del envío (no solo Radar).
4. Círculo de confianza: “llamar a Mamá” y “pedir confirmación a un contacto” (simulado).
5. Reporte + aviso al círculo después de cancelar (simulado, con semilla de reportes).
6. Modelo de impacto transparente: comisión, tiempo, pérdida evitada y supuestos.

### B. “Agente de remesas con mandato”

**Una frase:** *La IA no mueve plata por su cuenta; ejecuta solo el mandato que la persona firmó
(monto, destinatario, límite, frecuencia).*

- “Mándale 200 a Mamá cada mes; si la tasa baja de X, avísame.”
- El asistente compara, prepara y ejecuta dentro del mandato; todo lo demás requiere confirmación.
- Es más ambicioso y más alineado con banca agéntica, pero choca con la restricción de seguridad y
  con el pitch actual (“la IA no ejecuta”). Requiere otro nivel de confianza y auditoría.

### C. “Trust layer B2B para Belo”

**Una frase:** *No es una billetera nueva: es el módulo de envío seguro que Belo enciende sobre sus
corredores y su licencia.*

- El cliente final sigue en Belo; Mándale aporta la lectura del mensaje, la pausa y el circuito de
  confianza.
- Es el mejor encaje con el sponsor, pero exige mostrar la integración (API, corredor, marca) y
  renunciar a la fantasía de “otra billetera”.
- A y C son compatibles: A es la experiencia; C es el modelo de negocio.

## 6. Recomendación

**A + C.** El producto debe ser *“Belo Safe Send”*: una capa de confianza sobre los rieles de Belo,
con una sola historia y un solo momento. La pausa y el Radar no desaparecen: se convierten en el
motor y la interfaz de ese momento. La billetera es el escaparate, no la tesis.

Lo que **no** haría:
- Agregar más superficies (Telegram, otra pantalla, otro tab) y llamarlo innovación.
- Mantener Radar como pestaña principal si el envío no lo usa.
- Vender “IA” cuando la decisión es una regla; o vender “reglas” cuando la IA puede leer el mensaje.
- Usar los 41 USD de la semilla como evidencia sin un modelo de supuestos.
- Presentar un falso reclutador genérico si la historia fuerte es Mamá.

## 7. Demo 2.0 (5 minutos)

| # | Pantalla | Qué se dice |
|---|---|---|
| 1 | Inicio | “Valeria manda plata a su mamá en Bolivia. Hoy le llegó un mensaje raro.” |
| 2 | Pegar mensaje | “Mamá, cambié de número, mándame 800 a esta cuenta.” La app extrae el borrador y muestra el conflicto: número nuevo, cuenta nueva, mensaje urgente, reportes |
| 3 | Riesgo | “No es un semáforo: es la historia la que no cierra.” Pausa de 15 minutos |
| 4 | Verificación | “Llamar a Mamá” (simulado): no era ella. Cancelar |
| 5 | Cierre | “Protegiste 800” + reportar el número + avisar al círculo |
| 6 | Envío real | 200 a la Mamá real: total 200,50, ahorro 20,50, riesgo bajo, comprobante |
| 7 | Radar (opcional) | “Esto mismo, si el mensaje llega por WhatsApp, se comparte a Mándale.” |

## 8. Preguntas que el jurado va a hacer

- ¿Por qué Belo no lo construye solo? → Porque la señal de estafa y el circuito de confianza no son
  su core; Mándale se lo entrega como capa, no como competencia.
- ¿La IA decide? → No. La IA lee y explica; las reglas y la persona deciden. Es auditable.
- ¿De dónde salen los reportes? → En el prototipo, semilla simulada; en producción, red de usuarios
  y aliados. Hay que decirlo, no esconderlo.
- ¿Qué pasa después de enviar? → La pausa protege antes. Después, reporte y aviso al círculo; la
  recuperación post-envío es trabajo futuro, no promesa.
- ¿Cuál es el foso? → Datos de estafa por corredor + confianza de marca + integración con Belo. Hoy
  es una hipótesis; el prototipo debe mostrar el circuito, no solo la pantalla.

## 9. Decisión pendiente

Elegir una:
1. **Refoco A+C** (recomendado): un solo flujo mensaje→envío→pausa→verificación→reporte; demo con
   Mamá; deck nuevo; modelo de impacto.
2. **Solo narrativa**: mantener producto y contar mejor la historia actual. Más barato, pero el
   jurado sigue viendo dos productos.
3. **Tesis B**: agente con mandato. Más ambicioso, más riesgo, otro pitch.

Sin elegir, el próximo ciclo solo agrega pulido a una tesis que no está.
