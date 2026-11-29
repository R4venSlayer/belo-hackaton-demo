# Demo de 5 minutos — guion para el jurado

> URL pública: **https://mandale.trebollabs.com**
> Login visible en la pantalla de acceso (pista del build de `infra/desplegar.sh`).
> Todo es simulado: no se mueve dinero real.

## Antes de empezar (2 minutos)

- Abrir la URL en el teléfono, instalarla o dejarla en el navegador a 390 px.
- Verificar `/api/salud` y que el login muestre la pista de la contraseña.
- Si el build trae la pista, toca **Entrar a la demo**: entra en un toque sin teclear la contraseña.
- `sh .worktrees/fase-0-ui/infra/verificar_demo.sh` debe terminar en `DEMO LISTA` (contenedores, API, PWA, túnel).
- Dejar la app en **Inicio** y el teléfono conectado a corriente.
- Plan B: `http://localhost:8095` en el Mac y la captura del comprobante ya preparada.
- Kit: [deck PDF](presentacion/Mandale-deck.pdf), [QR](presentacion/qr-demo.png) y [video mudo de respaldo](presentacion/demo-respaldo.mp4).
- Si se ensayó antes: `sh db/herramientas/reiniciar_demo.sh` deja la semilla limpia.
- Plan B de Radar: el botón **Pegar** o los ejemplos de un toque.

## Guion (5 minutos, 7 pasos)

| # | Tiempo | En pantalla | Qué se dice |
|---|---|---|---|
| 1 | 0:00 | Inicio: saldo, cuentas, “Este mes” con **41,00 USD de ahorro vs banco**, y tarjeta “¿Te llegó algo raro?” (Radar) | “Valeria es freelancer en Buenos Aires. Cobra en dólares y le manda plata a su mamá en Bolivia.” |
| 2 | 0:30 | Enviar → Mamá → **200 USD** → cotización: **“Te descontamos 200,50 USD”**, tasa 6,8559, **“Ahorras 20,50 USD vs banco”** | “Elige a quién y cuánto. Un banco cobra ~21 USD y tarda 2 a 3 días; acá son 0,50 USD y segundos.” |
| 3 | 1:20 | Riesgo **bajo · 0 puntos** → confirmar → comprobante **“El dinero llegó”**, **“Ahorraste vs banco 20,50 USD”**, referencia corta. En Inicio, “Este mes” suma el ahorro del mes | “Mándale revisa 11 señales antes de mover un peso. Acá no hay nada raro.” |
| 4 | 2:00 | Enviar otro → **Nuevo destinatario** → Chile, cuenta pegada, **800 USD**, salir y volver 3 veces → riesgo **alto (75–95)** | “Ahora el caso que duele: alguien nuevo, cuatro veces el monto habitual y una cuenta pegada.” |
| 5 | 3:00 | Pantalla de riesgo: **“Riesgo alto”**, señales, **Esperar 15 minutos** → pausa con contador | “No la bloqueamos: le damos 15 minutos para pensarlo, la opción de mandar solo 100 o cancelar.” |
| 6 | 3:40 | Cancelar → **“Protegiste 800,00 USD”** → Analizar el mensaje | “Si cancela, no se movió nada: protegiste 800 dólares.” |
| 7 | 4:10 | Radar: compartir el mensaje del falso reclutador desde WhatsApp (o ejemplo) → veredicto, señales, “Qué hacer”, **“Analizado con reglas locales, sin enviar tus datos”** | “Y si la estafa llega por WhatsApp, se comparte a Mándale y te dice por qué es estafa, en segundos.” |
| 8 | 4:45 | Cierre | “Mándale no es una billetera más: es la primera que te frena antes de que mandes plata a un desconocido.” |

## Reglas para no fallar en vivo

1. **El 800 debe ir a un país sin envíos previos** (Chile) para que el riesgo alto no dependa de los cambios de pestaña: nuevo (25) + monto (20) + país nuevo (10) + cuenta pegada (20) = **75**.
2. **Pegar la cuenta de verdad** en el campo (no escribirla): dispara R9.
3. Salir y volver a la app 3 veces durante el envío suma R5; si se olvida, el caso sigue siendo alto por el país nuevo.
4. Nunca esperar los 15 minutos en vivo: mostrar el contador y cancelar.
5. Si el share de WhatsApp no aparece, usar el ejemplo **Falso reclutador** de Radar: mismo veredicto y mismas señales.
6. No mostrar Telegram como si estuviera desplegado: el bot no forma parte del túnel.
7. Si la red falla, el banner “Sin conexión” y el fallback de Radar son parte de la historia, no un error.

## Cierre técnico (si preguntan)

- Django + PostgreSQL con libro mayor; JWT en memoria; IA que **aconseja y no ejecuta**.
- Reglas locales + Gemini opcional: la app nunca queda muda.
- PWA instalable, icono propio, modo oscuro, sin scroll horizontal a 360/390.
- `npm test` (9), `manage.py test apps` (48) y axe sin violaciones en 12 pantallas.

## Validación del guion

Ejecutado **dos veces seguidas** sobre la URL pública, con la semilla limpia
(saldo 3.105,36 USD; 2 envíos en noviembre): **17,2 s** y **16,9 s** de interacción, sin errores
de consola. Resultados: total 200,50 USD y ahorro 20,50 USD; riesgo alto **85 puntos**; pausa
14:58; “Protegiste 800,00 USD”; Radar `probable_estafa` con `fuente: "local"`.
