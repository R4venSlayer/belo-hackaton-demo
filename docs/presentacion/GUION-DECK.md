# Guion del deck — 6 slides, ~5 minutos

> El deck es apoyo, no lectura. Cada slide tiene una idea; las frases de abajo son la versión corta.
> La demo vive en https://mandale.trebollabs.com y el acceso es **un toque** (“Entrar a la demo”).

## Slide 1 · Portada (0:00–0:25)

**Decir:** “Mándale es una billetera para mandar plata entre países en segundos. Pero la diferencia es lo que hace **antes** de que confirmes: te frena si el mensaje tiene señales de estafa.”

**Transición:** “El problema tiene dos caras.”

## Slide 2 · Problema (0:25–1:15)

**Decir:** “Mandar 200 dólares a casa cuesta alrededor de 21 dólares y tarda dos o tres días en la referencia bancaria que usamos en el prototipo. Mándale cobra 0,50 y llega en segundos.”

“Pero el costo que más duele no es la comisión: es la estafa. Un falso reclutador, un falso soporte del banco o un familiar con número nuevo. La decisión se toma con prisa y sin contexto.”

**Cuidado:** decir “referencia del prototipo”; no presentarlo como tarifa real.

## Slide 3 · Producto (1:15–2:15)

**Decir:** “El envío son cuatro decisiones y ninguna es automática: a quién, cuánto, qué riesgo y confirmar. En la cotización ves el total y el ahorro antes de seguir. En el seguimiento, once señales explican por qué un envío pide una pausa. La IA prepara, señala y explica; el dinero solo se mueve cuando la persona confirma.”

**Demo opcional:** Inicio → Enviar → Mamá → 200 → cotización.

## Slide 4 · Innovación (2:15–3:15)

**Decir:** “Radar entiende el mensaje y devuelve señales concretas y qué hacer, no un semáforo opaco. Si el riesgo es alto, la app no bloquea la cuenta: da 15 minutos, la opción de mandar solo una parte o cancelar. Y funciona sin Gemini: reglas locales, LLM opcional; el veredicto muestra su fuente. La IA aconseja, no ejecuta.”

**Demo:** Radar → ejemplo “Falso reclutador” → veredicto.

## Slide 5 · Prueba (3:15–4:05)

**Decir:** “En la semilla, el mes muestra 41 dólares de ahorro frente al banco; un envío de 200 ahorra 20,50. El caso de riesgo alto se detecta antes de mover plata. Técnicamente: Django y PostgreSQL con libro mayor, PWA que abre sin conexión con el último saldo sellado, 49 pruebas de backend y 17 de frontend, y CI en main. Cero llamadas N+1 al abrir Inicio.”

**Si preguntan por la IA:** “Gemini es opcional; sin clave, las reglas locales siguen respondiendo y el usuario ve ‘reglas locales, sin enviar tus datos’.”

## Slide 6 · Cierre (4:05–4:50)

**Decir:** “La demo son cinco minutos y cuatro pantallas: Inicio, 200 a Mamá, 800 a un contacto nuevo que termina en pausa y cancelación, y Radar. El QR lleva a la URL; el acceso es un toque.”

“Mándale no mueve tu dinero sin ti.”

**Cierre:** agradecer y ofrecer probar la demo en el teléfono.

## Preguntas probables

| Pregunta | Respuesta corta |
|---|---|
| ¿La IA mueve el dinero? | No. Prepara, explica y propone; la persona confirma. |
| ¿Qué pasa si Gemini falla? | Reglas locales; el veredicto muestra `fuente: local`. |
| ¿Es una app real? | Prototipo con datos simulados, PWA instalable, API real y libro mayor. |
| ¿Cómo ganan? | Comisión por envío; la referencia bancaria es del prototipo, no una tarifa. |
| ¿Qué falta para producción? | KYC/AML, proveedor de pagos real, cloud sin depender del Mac, acuerdos de cumplimiento. |
| ¿Y el bot de Telegram? | Existe, pero no es parte del pitch; la demo es la PWA. |

## Reglas de la demo en vivo

1. Usar **Entrar a la demo**; no teclear la contraseña.
2. El 800 va a un **contacto nuevo** y a un país sin envíos previos (Chile o Perú); pegar la cuenta y salir/volver 3 veces.
3. Nunca esperar los 15 minutos: mostrar el contador y cancelar.
4. Si el share de WhatsApp no aparece, usar el ejemplo de Radar.
5. Si la red falla, el modo sin conexión y el video de respaldo son parte de la historia.
6. No prometer Telegram en vivo ni un despliegue cloud que no está montado.
