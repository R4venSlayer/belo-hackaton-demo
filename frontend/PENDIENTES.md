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
- **Ahorro frente al banco:** lo calcula el backend (`ahorro_banco_usd` por ruta, §7.2); la PWA lo muestra sin restar
  nada (resuelto en M6).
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
- **`localStorage`:** resuelto en M6 (ver abajo).

## M6 de docs/PLAN_MULTIMONEDA.md: verificación (29-11-2026)

### Preguntas resueltas antes de M6
- **Ahorro frente al banco:** la cotización trae `ahorro_banco_usd` por ruta (contrato §7.2) = referencia del banco −
  `costo_total_usd`, mínimo 0, calculado en el backend. La PWA lo muestra tal cual. `resumen.ahorro_banco_usd` del envío
  usa la misma regla: 200 USD a Mamá → 17,50 USD (antes 20,50, que restaba solo la comisión). Las operaciones de la
  semilla, sin snapshot, siguen restando solo la comisión.
- **`localStorage`:** se quitaron `mandale.envios.<usuario>` y `mandale.ultimo` (se borró `src/ultimo.ts`). Al abrir la
  app se borran esas claves si quedaron de antes (`limpiarAlmacenamientoAnterior`). Quedan solo la huella aleatoria del
  dispositivo (`mandale.dispositivo`, regla R4) y el tema (`mandale-tema`): ninguna tiene montos ni envíos.
  - Recotizar (`/enviar?revisar=<id>`) carga el envío anterior con `GET /api/envios/{id}`.
  - Confirmar usa la `clave_idempotencia` del detalle.
  - El vencimiento del pendiente y "Confirmar antes de" usan `vence_en`, un campo nuevo y opcional de §7.9 que da el
    backend (`creado_en` + 30 min).
  - Los pausados ya venían de `GET /api/envios?estado=pausada`.
  - Se quitó el aviso "Pediste X, ahora llega Y": dependía del monto guardado en el navegador y de una resta en el
    cliente. Con M2 y M3 la evaluación usa el mismo cálculo que la cotización.
  - Sin red, la pantalla de inicio ya no muestra el último saldo conocido.

### Pruebas (todas en verde)
- Backend: 126 de 126, con crédito e inversiones. Incluye las 9 de cifras de la §12 y A1/A2, y los 2 casos de riesgo
  de la §12 (puntaje 0 bajo; 85 alto). Nuevas: ahorro por ruta (dominio y API), y `creado_en`/`vence_en` en el detalle.
- `db/`: 214 de 214. `verificar.py`: 6 de 6.
- Frontend: 24 de 24; `tsc --noEmit` y `vite build` sin errores (en `node:22-alpine`).

### Recorrido en el navegador (lo hace una persona con la sesión de Valeria)
Antes de empezar, la base debe estar en su estado inicial: `sh db/herramientas/reiniciar_demo.sh`.
1. Entrar como Valeria en `http://localhost`. Inicio: saldo USD 1.941,50 y ARS 1.629.400,00.
2. **USD por defecto.** Enviar → Mamá → "Pagar desde": debe estar marcada la cuenta USD. Monto 200 → Continuar.
   - Esperado: "Pagas 200,50 USD · llegan 1.371,12 BOB · costo total 3,50 USD (comisión 0,50 USD + cambio 3,00 USD)",
     "1 USD = 6,8556 BOB" y "Ahorras 17,50 USD".
   - Volver con "Editar datos", sin confirmar.
3. **Cambiar de cuenta vuelve a cotizar.** Con la cotización a la vista, elegir la cuenta ARS. Debe cotizar de nuevo con
   el mismo monto de destino (1.371,12 BOB) y mostrar el débito en ARS.
4. **Desde ARS.** Nuevo envío → Mamá → "Pagar desde" ARS → "Envía ARS" → 200.000 → Continuar.
   - Esperado: "Pagas 200.700,00 ARS · llegan 979,37 BOB · costo total 2,64 USD (comisión 0,50 + cambio 2,14)",
     "1 ARS = 0,004897 BOB" y ninguna casilla de recarga.
   - En el resumen lateral: "Te descontamos 200.700,00 ARS".
5. Continuar a confirmación → confirmar (si pide el propósito, elegir "Familia").
   - Esperado: en el seguimiento, "Te descontamos 200.700,00 ARS", "Equivale a 142,86 USD enviados" y "Costo total
     2,64 USD".
6. **Saldos.** Inicio: ARS 1.428.700,00 y USD 1.941,50 sin cambios.
7. **Historial.** Actividad: el envío aparece como −200.700,00 ARS.
8. **Mi dinero.** El "enviado" del mes suma 142,86 USD más que antes del envío.
9. **No alcanza.** Nuevo envío → Mamá → ARS → 1.700.000 → Continuar.
   - Esperado: "No te alcanza en tu cuenta ARS. Puedes pagar desde otra cuenta:" con un botón "Pagar desde USD (…)".
   - Al tocarlo, la cotización pasa a USD con el mismo monto de destino. Sin confirmar.
10. **Formato.** Un envío a Colombia o Chile muestra los pesos sin decimales (por ejemplo, 800.000 COP).
11. **Sin localStorage.** En las herramientas del navegador (Application → Local Storage) solo deben quedar
    `mandale.dispositivo` y `mandale-tema`. Después de "Salir", no queda ningún monto ni envío.
12. **Recotizar.** Dejar un envío pendiente más de 30 minutos, o abrir uno vencido: debe aparecer "La cotización venció"
    y "Actualizar cotización" debe abrir Enviar con el mismo destinatario, la misma cuenta y el mismo monto.
13. **Cambiar: acceso.** En Inicio, botón "Cambiar"; en Mi dinero (Análisis), enlace "Cambiar entre mis cuentas".
    Los dos abren `/cambiar` con los saldos de las cuentas. (5.000 COP → ARS no aplica a Valeria: no tiene cuenta COP).
14. **Cambiar 140.000 ARS → USD.** "De" ARS, "A" USD, monto 140.000 → "Ver cuánto recibo".
    - Esperado: "Recibes 98,50 USD · costo 1,50 USD", "Pagas 140.000,00 ARS" y "1 ARS = 0,000704 USD".
    - Confirmar: "Listo: cambiaste 140.000,00 ARS por 98,50 USD"; los saldos de la pantalla pasan a ARS 1.489.400,00
      y USD 2.040,00. Actividad muestra la conversión.
15. **Cambiar 100 USD → ARS.** "De" USD, "A" ARS, monto 100.
    - Esperado: "Recibes 137.900,00 ARS · costo 1,50 USD" y "1 USD = 1.379,00 ARS".
    - Confirmar: saldos USD 1.940,00 y ARS 1.627.300,00 (después del paso 14).
16. **Mínimo.** "De" ARS, monto 1.000 → "El mínimo para convertir es 1.400,00 ARS."
17. **No alcanza.** "De" ARS, monto 2.000.000 → la cotización muestra "No te alcanza: tienes … en tu cuenta ARS".
    Al confirmar: "No te alcanza: faltan … ARS." y los saldos no cambian.
18. **Sin localStorage.** Después de cambiar, en Application → Local Storage siguen solo `mandale.dispositivo` y
    `mandale-tema`.
19. Al terminar: `sh db/herramientas/reiniciar_demo.sh` para dejar la demo como al principio.

## M7b de docs/PLAN_MULTIMONEDA.md: pantalla "Cambiar" (29-11-2026)

- Ruta `/cambiar` (pantalla de Inicio, como Crédito e Inversiones). Acceso desde el botón "Cambiar" de Inicio y desde
  "Cambiar entre mis cuentas" en Mi dinero.
- **Selectores:** "De" muestra las cuentas con saldo, USD primero. "A" muestra las monedas del catálogo distintas del
  origen y sin las digitales (USDT). Cada monto con los decimales del catálogo (`setDecimales`).
- **Cotizar:** `POST /api/conversiones/cotizar` → "Recibes 98,50 USD · costo 1,50 USD", con lo que se paga y la tasa.
  Cambiar cualquier dato descarta la cotización.
- **Confirmar:** `POST /api/conversiones`, con una `clave_idempotencia` nueva por intento: se renueva con cada
  cotización y después de confirmar. Un reintento de la misma cotización reusa la clave y no duplica.
  - Al terminar se muestran los `saldos` de la respuesta y un enlace a la actividad.
- **Mensajes:**
  - El mínimo usa `detalles.minimo_origen` en la moneda de origen ("El mínimo para convertir es 1.400,00 ARS.").
  - El saldo insuficiente usa `detalles.faltan` ("No te alcanza: faltan … ARS.").
  - Si la cotización ya muestra que el saldo no cubre el monto, se avisa antes de confirmar. Es una comparación con las
    cifras de la API, no un cálculo.
- **Sin aritmética de dinero y sin `localStorage`:** `src/cambio.ts` solo elige monedas, normaliza el texto del monto y
  arma los mensajes con las cifras de la API.
- **Pruebas:** 30 en verde, 6 nuevas en `tests/cambio.test.ts`:
  - cuentas de origen;
  - monedas de destino;
  - lectura del monto;
  - mensaje del mínimo;
  - mensaje de lo que falta;
  - otros errores.

  `tsc --noEmit` y `vite build` sin errores.
- **Verificado contra la API real** (cotizar, sin confirmar para no mover la demo):
  - 140000 ARS → 98,50 USD, costo 1,50, tasa 0,000704;
  - 100 USD → 137900 ARS;
  - 1000 ARS → 400 con mínimo 1400 ARS;
  - 2000000 ARS cotiza con saldo de origen 1629400 (la pantalla avisa que no alcanza).

  Confirmar y los saldos de la respuesta están cubiertos por las pruebas del backend (`test_conversiones.py`). Falta el
  recorrido en el navegador (pasos 13 a 18).
