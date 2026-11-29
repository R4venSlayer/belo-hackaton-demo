# PWA de envíos

## Contratos disponibles

- La PWA usa la API del mismo origen bajo `/api`. En desarrollo, Vite reenvía esas llamadas al Caddy local. Se puede configurar otra base con `VITE_API_URL` al compilar.
- La persona inicia sesión con la cuenta demo y la contraseña de `DEMO_PASSWORD`. El acceso JWT vive en memoria. La renovación usa la cookie segura del backend y una promesa compartida.
- La cotización empieza con `modo: recibe`. La evaluación recibe `monto_usd` y vuelve a cotizar. El monto definitivo de destino se presenta antes de confirmar. Los importes en USD y la comisión aparecen desglosados porque la API devuelve ambos valores por separado.
- La transferencia pendiente vence a los 30 minutos según §7.1. El detalle no incluye la fecha de creación ni el vencimiento del pendiente. Para envíos iniciados aquí, el navegador estima el límite desde la evaluación. El servidor decide si admite la confirmación. Actualizar la cotización cancela el pendiente anterior y conserva el monto y el destinatario.
- El historial de movimientos devuelve solo operaciones completadas. La PWA complementa el historial con las referencias creadas por la persona en este navegador y consulta el estado de cada una al backend. Para retomar pendientes en otro dispositivo haría falta un listado autenticado de operaciones pendientes y un mecanismo para confirmar allí con la clave original.
- La PWA prepara borradores con el endpoint de §9.3. El texto del portapapeles y la cuenta propuesta solo se mantienen en memoria durante la revisión. Una moneda ambigua requiere selección explícita.
- El proveedor es simulado. Un envío completado representa una acreditación dentro de la demo.
- `evaluar` envía `senales` (§7.3): `pego_cuenta` solo si la cuenta se pegó al crear el destinatario en este envío, y `cambios_pestana` cuenta las vueltas a la app desde que se abrió "Enviar". También envía el `mensaje` opcional (máx. 200) y el encabezado `X-Dispositivo`, una huella aleatoria guardada en este navegador para la regla R4.
- El acceso se renueva unos 60 s antes de `expires_in` (§2.2.3).
- Riesgo alto: la PWA ofrece `parcial` hasta `monto_parcial_max_usd`, y al cancelar muestra `monto_protegido_usd` si `estafa_evitada`.
- Pantallas nuevas: "Mi dinero" (§5.1–5.7), "¿Es estafa?" (§9.2, con respaldo propio ante `503`) y "Ajustes" (§5.8 y Telegram §8.1, 8.2, 8.4).
- La cotización muestra el ahorro frente a `referencia_banco_tradicional`, que es un supuesto del prototipo.
- Pendiente: verificar el registro del service worker en un navegador normal; el navegador integrado de pruebas lo rechaza aunque `/sw.js` responde 200.

## Crédito e inversiones (fase C3)

- **Pantallas nuevas**:
  - "Crédito" (`/credito`, contrato §13): perfil con factores y cómo mejorar, simulador (monto y plazo, con CFT y cronograma), oferta firme con consentimiento explícito, y mis créditos (pagar cuota, adelantar, cancelar, arrepentimiento, débito automático).
  - "Inversiones" (`/inversiones`, §14): catálogo con riesgo, rendimiento y compatibilidad con el perfil; gráfico del valor cuota; simulación de cada orden con fechas y comisión; advertencia obligatoria fuera del perfil; posiciones y órdenes en curso.
- **Tarjetas**: Inicio muestra una de crédito (límite, próxima cuota o cuota vencida) y una de inversiones. "Mi dinero" muestra la deuda y la valorización aparte del saldo.
- **Cifras**: la PWA no calcula nada. Cada operación usa una `clave_idempotencia` nueva por intento.
- **Verificado en el navegador** con Valeria:
  - Inicio, perfil, simulador, oferta firme (el botón de aceptar se habilita solo con el consentimiento), cronograma y vista en celular.
  - Catálogo, gráfico y simulación de inversiones, con la advertencia de perfil.
- **Sin verificar en el navegador**: aceptar el crédito y las órdenes reales. Habrían movido el saldo de la demo; los flujos están cubiertos por las pruebas del backend. Tampoco se vieron las vistas de Martín (en mora) y Rosa (constructor): hace falta iniciar sesión con esas cuentas.
- **Pendiente para C4**: el asistente todavía no conoce las pantallas `credito` e `inversiones`.

## Crédito e inversiones sobre el rediseño (docs/diseno)

- Crédito (`/credito`) e Inversiones (`/inversiones`) son pantallas **push desde Inicio**, no tabs nuevas: la tab bar sigue con 4 (Inicio, Enviar, Actividad, Radar) y la tab activa es Inicio, como en Destinatarios. Se entra desde la sección "Crédito e inversiones" de Inicio, desde Análisis o desde el asistente.
- Usan los tokens (`tokens.css`), el modo oscuro, `Empty`, los skeletons y los iconos del sistema (se agregaron `billete` y `tendencia`, trazo Lucide).
- La mora y el riesgo de perfil usan `--aviso`, no rojo. Un rendimiento negativo va en tinta, con su signo. El acento solo marca la acción principal.
- Las cuotapartes se muestran con sus 6 decimales: no son dinero.

## M5 de docs/PLAN_MULTIMONEDA.md: pagar desde cualquier cuenta (29-11-2026)

- **Selector "Pagar desde"** en Enviar, con cada cuenta y su saldo (`GET /api/me/saldo`). Envía `moneda_origen` en
  `cotizar` y, en `evaluar`, `moneda_origen` y `monto_origen` (con USD, `monto_usd` como antes).
  - Por defecto USD. Si el borrador del asistente trae `moneda_pago` de una cuenta propia, se preselecciona; si no la
    trae (M4 no está hecho) o no hay cuenta en esa moneda, queda USD (`origenInicial` en `src/envio.ts`).
  - Cambiar de cuenta con una cotización a la vista vuelve a cotizar con el mismo monto de destino (`modo: recibe`).
- **Cotización:** "Pagas 200.700,00 ARS · llegan 979,37 BOB · costo total 2,64 USD (comisión 0,50 USD + cambio
  2,14 USD)". Cada ruta muestra su `costo_total_usd`; el tipo de cambio es "1 ARS = 0,004897 BOB". El resumen lateral
  muestra débito, monto y comisión en la moneda de origen, más el costo total en USD.
- **Ahorro frente al banco:** ahora resta `costo_total_usd` de la ruta (antes, solo la comisión). Ojo: esa resta la hace
  el cliente, como ya la hacía antes; el contrato pide no hacer aritmética de dinero en la PWA. **Pregunta:** ¿se
  agrega `ahorro_banco_usd` a la cotización (§7.2) para que la calcule el backend?
- **No alcanza:** si `saldo_origen` < `debito_origen`, se avisa y se ofrecen primero las otras cuentas que sí cubren el
  envío. La PWA no calcula el débito: pide a la API la cotización desde cada otra cuenta (`modo: recibe`, mismo monto
  de destino) y compara `saldo_origen` con `debito_origen`. La recarga solo aparece con origen USD (la API devuelve
  `recarga.necesaria = false` en otro caso).
- **Seguimiento:** "Te descontamos" usa `debito_origen` en la moneda de origen; con otra moneda agrega el equivalente en
  USD y el costo total. El parcial informa la parte y el resto en la moneda de origen.
- **Historial e inicio:** ya mostraban `monto` y `moneda` tal como vienen de `/api/me/movimientos` (M1 hace que lleguen
  en la moneda de origen).
- **Formato:** `money()` usa los decimales de cada moneda (`setDecimales` con `monedas` de `GET /api/catalogos`; por
  defecto los de `mandale.moneda`): 1.941,50 USD, 200.700,00 ARS, 800.000 COP. ARS lleva 2 decimales en el catálogo,
  por eso es "200.700,00 ARS" y no "200.700 ARS" como dice el plan. Las tasas menores que 1 usan 6 decimales.
- **Pruebas** (`npm test`, en un contenedor `node:22-alpine` porque esta máquina no tiene Node): 24 en verde, 7 nuevas:
  - decimales por moneda;
  - reemplazo de los decimales por los del catálogo;
  - tasa cruzada con 6 decimales;
  - `origenInicial` con y sin `moneda_pago`, y con moneda sin cuenta;
  - `alcanza`.

  `tsc --noEmit` y `vite build` sin errores.
- **Verificado contra la API real** (la misma secuencia de llamadas de la PWA, con la sesión de Valeria):
  - catálogo con COP y CLP en 0 decimales;
  - cuentas USD 1941,5 y ARS 1629400;
  - por defecto USD: paga 200,50 USD, llegan 1371,12 BOB, costo 3,50 (cambio 3,00), banco 21;
  - desde ARS: paga 200700 ARS, llegan 979,37 BOB, costo 2,64 (cambio 2,14), tasa 0,004897, sin recarga;
  - 1700000 ARS no alcanza (1700700 > 1629400) y la cuenta USD sí (1214,67 USD ≤ 1941,5).
- **Sin verificar en el navegador:** la pantalla con la sesión iniciada. El agente no tiene acceso a `DEMO_PASSWORD`;
  hace falta que alguien inicie sesión en el navegador para revisar el selector, la cotización y el aviso de saldo.
  El token sigue solo en memoria.
- **Ya existía, fuera de M5 (pregunta):** la PWA guarda en `localStorage` referencias de envíos con montos
  (`mandale.envios.<usuario>`, en `src/api.ts::remember`) y el último saldo y ahorro (`mandale.ultimo`, en
  `src/ultimo.ts`). M5 no agrega nada a `localStorage`. ¿Se quitan esos dos para cumplir "no guardar montos ni envíos
  en localStorage"?
