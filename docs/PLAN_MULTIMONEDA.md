# Mándale: plan de trabajo para enviar desde cualquier moneda (A15)

> Fecha: 28-11-2026. Destino: `docs/PLAN_MULTIMONEDA.md`. Afecta a: contrato, `db/`, `backend/`, IA y PWA.
> **Alcance: solo la funcionalidad de la transacción** (contrato, `db/`, `backend/` y PWA). Nada de infraestructura ni
> despliegue (`infra/`, Caddy, Cloudflare, respaldos): eso lo maneja otra persona.
> Requisitos previos ya cumplidos: A1 (tasas desde la base, `d721abc`) y A2 (mes por defecto, `35b1b04`).
> Reglas de `CLAUDE.md`: un hito a la vez, pruebas en verde, commit pequeño y detenerse.
>
> **Estado:** M0 hecho en `b6a5ee5` y `9679a86`. Siguiente: M1. Una versión anterior de este archivo numeraba los
> hitos B1 a B6; equivalencia: B1 = M2, B2 + B3 = M3, B4 se reemplaza por M1 (la corrección va en `db/`), B5 = M4,
> B6 = M6. M5 (PWA) es nuevo respecto de esa versión.

---

## 1. Requisito

**RF-31 (nuevo).** Al enviar dinero, la persona elige **desde qué cuenta paga** (USD, ARS, COP…). El sistema calcula la
tasa entre la moneda de origen y la moneda del destinatario, muestra el costo total y debita **en la moneda elegida**.

**Criterios de aceptación**
1. La cotización muestra, para la moneda elegida: cuánto paga (monto + comisión), cuánto llega, la tasa aplicada y el
   costo total en USD (comisión + margen de cambio).
2. Si la moneda de origen es igual a la de destino, no hay margen de cambio.
3. Al confirmar, el débito sale **solo** de la cuenta elegida. Si no alcanza: `409 saldo_insuficiente` con lo que falta
   en esa moneda.
4. Movimientos muestra el envío en la moneda en que salió (por ejemplo, −200.700 ARS).
5. El antifraude, el resumen y el gasto por destinatario siguen usando el equivalente en USD.
6. Sin `moneda_origen`, todo funciona igual que hoy (origen USD). Las cifras de la §12 no cambian.

---

## 2. Decisiones (propuestas por defecto; confirmar antes del hito M0)

| # | Decisión | Propuesta |
|---|---|---|
| DM1 | ¿Se mantiene la recarga? | Sí en la API, **solo con origen USD** (la semilla la usa). Con otro origen se ignora. La PWA ofrece primero "Paga desde tu cuenta en ARS" |
| DM2 | ¿En qué moneda se cobra la comisión? | En la **moneda de origen**, convertida desde la comisión en USD de la ruta. Todo el débito sale de una sola cuenta. `comision_usd` se sigue guardando en USD |
| DM3 | ¿En qué moneda recibe el destinatario? | En la de su país (`destinatario.moneda`). Recibir en USD sería otro requisito |
| DM4 | ¿Cuál es el margen de cambio? | 1,5 %, aplicado **una sola vez** a la tasa cruzada y solo si las monedas son distintas |
| DM5 | ¿La recarga dentro de un envío lleva margen? | **Sí**, el mismo 1,5 % de la conversión (M7). Si no, recargar dentro de un envío saldría más barato que convertir. No cambia la §12: la recarga de la semilla ya está guardada |
| DM6 | ¿Hay monto mínimo de conversión? | **Sí: el equivalente a 1 USD** en la moneda de origen (por ejemplo, 4.000 COP o 1.400 ARS) |

---

## 3. Reglas de cálculo

Todas las tasas de la base están en "unidades por 1 USD" (`v_tasa_vigente`; USD vale 1). Todo con `Decimal`.

```
tasa_mercado    = tasa_destino / tasa_origen
tasa_aplicada   = tasa_mercado × (1 − 0,015)   si origen ≠ destino;  tasa_mercado si son iguales
monto_destino   = monto_origen × tasa_aplicada        redondeado a los decimales de la moneda destino
monto_usd       = monto_origen / tasa_origen          6 decimales (antifraude, resumen, perfil)
comision_origen = comision_usd × tasa_origen          redondeado a los decimales de la moneda origen
debito_origen   = monto_origen + comision_origen      en la cuenta de la moneda origen
cambio_usd      = monto_usd × (1 − tasa_aplicada / tasa_mercado)   redondeado a 2 decimales (ROUND_HALF_UP)
costo_total_usd = comision_usd + cambio_usd                         2 decimales; suma exacta de lo que se muestra
```

- **Modo "recibe"** (la persona fija lo que debe llegar): `monto_origen = monto_destino / tasa_aplicada`, redondeado
  **hacia arriba** a los decimales de la moneda origen.
- **Precisión:** `monto_destino` se calcula con la tasa **sin redondear**. `operacion.tasa_aplicada` (6 decimales) se
  guarda solo como referencia: con tasas cruzadas pequeñas (ARS → BOB ≈ 0,0049), redondearla antes de multiplicar
  cambia el resultado.
- **`costo_total_usd` va por ruta** (cada ruta tiene su comisión: QR 3,50 y bancaria 7,00 USD para 200 USD). El
  `costo_total_usd` de primer nivel es el de la ruta recomendada, por compatibilidad.
- **El campo existente `tasa` es igual a `tasa_aplicada`:** unidades de la moneda destino por **1 unidad de la moneda
  de origen**. Con origen USD significa lo mismo que hoy.
- **Tasas:** las de la base (`v_tasa_vigente`), como ya hace el backend desde A1.

**Casos de referencia** (ARS 1.400, BOB 6,96, COP 4.000; ruta QR, comisión 0,50 USD):

| Caso | Paga | Llega | Débito | `monto_usd` | Costo total |
|---|---|---|---|---|---|
| USD → BOB, 200 USD | 200 USD | 1.371,12 BOB | 200,50 USD | 200,000000 | 3,50 USD |
| ARS → BOB, 200.000 ARS | 200.000 ARS | 979,37 BOB | 200.700 ARS | 142,857143 | 2,64 USD |
| ARS → ARS, 100.000 ARS | 100.000 ARS | 100.000 ARS | 100.700 ARS | 71,428571 | 0,50 USD |
| COP → BOB, 800.000 COP | 800.000 COP | 1.371,12 BOB | 802.000 COP | 200,000000 | 3,50 USD |

El primer caso cambia frente a hoy (1.371,19 BOB), porque hoy el margen se aplica en dos pasos (0,99 × 0,995).

---

## 4. Hitos

### M0. Contrato (docs) ✅ `b6a5ee5`, `9679a86`
Todos los campos nuevos son **opcionales**: sin ellos, todo funciona como hoy.


| Endpoint | Entrada nueva | Salida nueva |
|---|---|---|
| §7.2 `POST /api/envios/cotizar` | `moneda_origen` (por defecto `USD`; con `modo="envia"`, `monto` está en esa moneda) | `moneda_origen`, `tasa_mercado`, `tasa_aplicada`, `costo_total_usd` con desglose (`comision_usd`, `cambio_usd`), por ruta `comision_origen` y `debito_origen`, y `saldo_origen`. `recarga` solo con origen USD |
| §7.3 `POST /api/envios/evaluar` | `moneda_origen` y `monto_origen` (si llega solo `monto_usd`, el origen es USD) | En `resumen`: `moneda_origen`, `monto_origen`, `debito_origen`, `costo_total_usd` |
| §7.5 `confirmar`, §7.9 detalle | — | Los mismos campos de `resumen`; `saldos` con las cuentas que cambiaron |
| §7.7 `parcial` | — (`monto_usd` sigue siendo el límite en USD) | `monto_origen` y `moneda_origen` de la parte y del resto |
| §3 `409 saldo_insuficiente` | — | `detalles.faltan` y `detalles.moneda` (se mantiene `faltan_usd`) |
| §5.3 movimientos | — | En envíos, `monto` y `moneda` son los de la cuenta de origen, comisión incluida |
| §9.3 y §9.4 borrador | — | `moneda_pago` (opcional): la cuenta desde la que se paga |

- La §12 no cambia (las cifras de Valeria salen de USD). Corregir el ejemplo de §7.2 a 1.371,12 BOB (A14).
- **Aceptación:** el equipo aprueba los cambios antes de M3 (regla de cambios del contrato).

### M1. Base de datos (`db/`)
- `v_movimiento`: en envíos, `monto` = suma de los asientos del envío sobre la cuenta de `moneda_origen` (lo que salió de
  verdad) y `moneda` = `moneda_origen`. `monto_usd` sigue siendo `−(monto_usd + comision_usd)`.
- No cambian tablas ni columnas.
- **Pruebas:** las cifras de la §12 siguen iguales (`test_semilla_valeria.py`); un envío de prueba desde ARS aparece con
  −200.700 ARS en `v_movimiento` y suma 142,857143 a `enviado` en `v_resumen_mensual`.

### M2. Backend: cálculo de la cotización (sin base)
- `apps/envios/dominio/cotizacion.py`: `cotizar(...)` recibe `tasa_origen`, `tasa_destino` y `moneda_origen`, y aplica la
  sección 3. Un solo margen (`MARGEN_CAMBIO = 0,015`), en un solo lugar; se elimina el doble margen.
- Funciones puras, sin acceso a la base.
- **Pruebas** (`test_dominio.py`): los 4 casos de referencia; modo "recibe" con redondeo hacia arriba; origen igual a
  destino sin margen; monedas con 0 decimales (COP, CLP).

### M3. Backend: flujo del envío
- `cotizar`: acepta `moneda_origen`, valida que la persona tenga esa cuenta (`400 datos_invalidos` si no), tasas desde
  `tasa_vigente` (A1), saldo de esa cuenta en la respuesta.
- `evaluar`: guarda `moneda_origen`, `monto_origen` y `monto_usd`. El motor recibe `monto_usd`; la regla de saldo de A4
  mira la cuenta de origen (convertida a USD). La idempotencia incluye `moneda_origen` en la solicitud comparada.
- `_ejecutar` (confirmar): débito en `usuario.cuenta(op.moneda_origen)` por `monto_origen + comision_origen`. Recarga
  solo si el origen es USD (DM1). `saldo_insuficiente` con lo que falta en esa moneda.
- **Cuentas:** `Usuario.cuenta(moneda)` hoy usa `get_or_create` y crea cuentas vacías sin avisar (incluso al cotizar).
  Separar en `cuenta(moneda)` (solo busca; si no existe → `400 datos_invalidos`, "No tienes cuenta en BOB") y
  `cuenta_o_crear(moneda)` (solo para acreditar, por ejemplo la cuenta destino de una conversión).
- `parcial`: la hija hereda `moneda_origen`; el límite se compara en USD; la parte se cobra en la moneda de origen. La
  comisión se cobra **una sola vez** (resuelve A13): la paga la parte enviada primero y el resto queda con comisión 0.
- **Pruebas** (`test_flujos.py`): ARS → BOB de punta a punta con el débito exacto de 200.700 ARS y el saldo USD sin
  cambios; saldo insuficiente en ARS; parcial desde ARS con una sola comisión; confirmar dos veces con la misma clave no
  duplica asientos; un envío sin `moneda_origen` se comporta como hoy; cotizar con una moneda sin cuenta responde `400`
  y no crea ninguna fila en `cuenta`.

### M4. IA: borrador y asistente (`apps/ia/`)
> **A cargo del responsable del asistente; fuera del alcance de este agente** (decisión del 29-11-2026). El agente no
> toca `apps/ia/` ni sus pruebas. M5 funciona sin `moneda_pago`: si el borrador la trae, la PWA la usa.

- El borrador separa `moneda_pago` (origen: una cuenta de la persona) de la moneda del monto. "Mándale 200 mil pesos
  argentinos a mi mamá" → `moneda_pago = ARS`, monto 200.000 en ARS, destino BOB.
- La validación acepta como moneda de pago cualquier moneda en la que la persona **tenga cuenta**; deja de rechazar ARS
  para un destino en Bolivia. Una moneda sin cuenta se pregunta, no se supone.
- **Pruebas** (`test_asistente.py`): la frase anterior arma el borrador correcto; una moneda sin cuenta devuelve la
  pregunta.

### M5. PWA (`frontend/`)
- **Selector "Pagar desde"** en Enviar, con cada cuenta y su saldo (de `GET /api/me/saldo`); por defecto USD. Envía
  `moneda_origen` en `cotizar` y `evaluar`.
- **Cotización:** "Pagas 200.700 ARS · llegan 979,37 BOB · costo total 2,64 USD (comisión 0,50 + cambio 2,14)". El
  ahorro frente al banco se calcula con `costo_total_usd`, no solo con la comisión.
- **Saldo insuficiente:** si no alcanza en la cuenta elegida, ofrecer primero otra cuenta con saldo suficiente; la
  recarga solo si el origen es USD.
- **Confirmación y detalle:** mostrar `debito_origen` en la moneda de origen.
- **Historial e inicio:** monto y moneda tal como vienen de `/api/me/movimientos`.
- **Borrador del asistente:** si trae `moneda_pago`, preseleccionar esa cuenta; si no la trae (hasta que exista M4), USD.
- **Formato:** montos con los decimales de cada moneda (del catálogo): 1.941,50 USD, 200.700,00 ARS, 800.000 COP.
- **Pruebas** (si la PWA tiene pruebas; si no, lista de verificación manual en `frontend/PENDIENTES.md`): cambiar de
  cuenta vuelve a cotizar; el débito mostrado coincide con el de la API; el formato respeta los decimales.

### M6. Verificación de punta a punta
- Con la semilla y la PWA: enviar 200.000 ARS a Mamá → débito 200.700 ARS, el saldo USD no cambia, en el historial
  aparece −200.700 ARS y Mi dinero suma 142,86 a "enviado" de su mes.
- Enviar 200 USD a Mamá sin tocar el selector → igual que hoy (salvo la tasa de A14).
- Las 9 pruebas de cifras de la §12 y de A1/A2 (`apps/gestion/tests/test_cifras_valeria.py`) siguen en verde.
- Los 2 casos de riesgo de la §12 dan el mismo nivel.

### M7. Convertir entre mis cuentas (RF-32)

**Requisito.** La persona convierte dinero entre sus propias cuentas (por ejemplo, 5.000 COP → ARS). Elige la cuenta de
origen, la moneda de destino y el monto; ve cuánto recibe, la tasa y el costo; y confirma.

**Reglas**
- **Cálculo:** la misma tasa cruzada de la sección 3 (M2), con el margen de 1,5 % (DM4). Sin comisión fija: el costo es
  solo el margen (`cambio_usd`).
- **Mínimo:** el equivalente a 1 USD en la moneda de origen (DM6). Menos → `400 datos_invalidos` con el mínimo en esa moneda.
- **Monedas:** origen y destino distintos y activos en el catálogo; la persona debe tener la cuenta de origen. La cuenta de
  destino se crea si no existe (`cuenta_o_crear`, de M3).
- **Sin evaluación de riesgo:** el dinero no sale de la persona.
- **Contabilidad:** una operación `conversion` (categoría `conversiones`) con dos asientos: −`monto_origen` en la cuenta
  de origen y +`monto_destino` en la de destino. El trigger impide el saldo negativo (`409 saldo_insuficiente`).
- **Idempotencia:** `clave_idempotencia`, con las mismas reglas que los envíos.
- **Efectos que no requieren cambios:** aparece en `/api/me/movimientos`; si es de la moneda local de la persona a USD,
  entra en `/api/me/rendimiento`.
- **Recarga (DM5):** `plan_recarga` usa la misma regla de conversión, con margen.

**Casos de referencia** (ARS 1.400, COP 4.000):

| Caso | Paga | Recibe | Tasa aplicada | `monto_usd` | Costo |
|---|---|---|---|---|---|
| 5.000 COP → ARS | 5.000 COP | 1.723,75 ARS | 0,34475 | 1,250000 | 0,02 USD |
| 140.000 ARS → USD | 140.000 ARS | 98,50 USD | 0,000704 (1 ÷ 1.400 × 0,985) | 100,000000 | 1,50 USD |
| 100 USD → ARS | 100 USD | 137.900 ARS | 1.379 | 100,000000 | 1,50 USD |
| 3.000 COP → ARS | — | — | — | 0,75 | `400`: el mínimo es 4.000 COP |

#### M7a. Contrato y backend
- **Contrato** (sección nueva §7.11, campos todos nuevos):
  - `POST /api/conversiones/cotizar` (solo PWA): `{"desde": "COP", "hacia": "ARS", "monto": 5000}` →
    `{"desde", "hacia", "monto_origen", "monto_destino", "tasa_mercado", "tasa_aplicada", "monto_usd", "cambio_usd",
    "saldo_origen", "minimo_origen"}`. No guarda nada.
  - `POST /api/conversiones` (solo PWA): lo mismo + `clave_idempotencia` → `201` con `operacion_id`, los montos y
    `saldos` (todas las cuentas). Errores: `400 datos_invalidos`, `409 saldo_insuficiente`, `409 clave_repetida_otros_datos`.
  - §7.2 y §7.5: la recarga lleva el margen de 1,5 % (DM5).
- **Backend:** nuevo `apps/envios/conversiones.py` (o el lugar que use el resto del flujo de dinero) que reutiliza el
  cálculo de M2 y `apps/operaciones/servicios.py` para los asientos. El bot no tiene acceso (§2.4).
- **Pruebas primero:** los 4 casos de referencia; saldo insuficiente; misma moneda → `400`; moneda sin cuenta de
  origen → `400` sin crear filas; la cuenta de destino se crea si no existe; misma clave dos veces → una sola
  operación; después de 140.000 ARS → USD, el rendimiento incluye la conversión; la recarga de un envío ahora
  aplica el margen. Las 9 pruebas de cifras de la §12 siguen en verde.

#### M7b. PWA
- Pantalla **"Cambiar"** (acceso desde el inicio y desde Mi dinero): selector "De" (cuentas con saldo), selector "A"
  (monedas del catálogo, distinta del origen), monto, cotización ("Recibes 1.723,75 ARS · costo 0,02 USD") y confirmar.
- Mensaje claro si el monto es menor al mínimo o si no alcanza el saldo.
- Al confirmar, actualizar los saldos que se muestran; la conversión aparece en el historial.
- Se puede hacer junto con M5 (las dos usan selectores de cuenta y el formato por moneda).

---

## 5. Orden y dependencias

```
Decisiones DM1–DM4 ─▶ M0 contrato ─▶ M1 db ─┐
                                M2 cálculo ─┼─▶ M3 flujo ─┬─▶ M5 PWA ─▶ M6
                                            │             ├─▶ M4 IA (responsable del asistente)
DM5–DM6 ────────────────────────────────────┴─────────────┴─▶ M7a conversión ─▶ M7b PWA
```

| Hito | Depende de | Responsable |
|---|---|---|
| M0 | DM1 a DM4 | Equipo (docs) |
| M1 | M0 | db |
| M2 | M0 | Backend |
| M3 | M1 y M2 | Backend |
| M4 | M3 | Responsable del asistente (`apps/ia/`); fuera del alcance de este agente |
| M5 | M3 (no depende de M4: sin `moneda_pago` en el borrador, el formulario usa USD) | Frontend |
| M6 | Todo lo anterior | Todos |
| M7a | M2, M3, DM5 y DM6 | Backend |
| M7b | M7a (se puede combinar con M5) | Frontend |

**Relación con otros ajustes:** A1 y A2 ya están hechos; A13 (comisión única en el parcial) se resuelve en M3;
A14 (costo total y ejemplo del contrato) queda cubierto por M0, M2 y M5.

---

## 6. Prompts para el agente

**Siguiente hito (M1 → M2 → M3 → M6 → M7a → M7b)**
```
Continúa con el siguiente hito de docs/PLAN_MULTIMONEDA.md. Alcance: solo la funcionalidad de la
transacción; no toques infra/ ni temas de despliegue. Escribe primero las pruebas del hito; usa las reglas
de cálculo y los casos de referencia de la sección 3. Todo con Decimal. Sin moneda_origen, el
comportamiento debe ser igual al de hoy. Corre todas las pruebas (backend y db), actualiza el PENDIENTES.md
de la carpeta, commit pequeño y detente.
```

**Hito de la PWA (M5)**
```
Ejecuta el hito M5 de docs/PLAN_MULTIMONEDA.md en frontend/. Usa solo los campos del contrato actualizado en M0.
El token sigue solo en memoria; no guardes montos ni envíos en localStorage. Textos en español neutro.
Verifica contra la API real (no mocks), anota la verificación en frontend/PENDIENTES.md, commit pequeño y detente.
```
