# Mándale: plan de ajuste del backend

> Fecha: 28-11-2026. Revisado contra `main` después de los dos `git pull` (fast-forward).
> Fuentes de verdad: `docs/DECISIONES.md` → `docs/contratos_api.md` → `docs/modelo_datos.md` → `infra/CONTENEDORES.md`.
> Reglas de `CLAUDE.md`: un ajuste a la vez, pruebas en verde, commit pequeño; lo no definido va a
> `backend/PENDIENTES.md` con una pregunta.
>
> Este documento reemplaza la versión anterior (hitos H0 a H11): el backend ya implementó casi todo el contrato.
> Lo que queda son **ajustes** (A1 a A12) para que cumpla las decisiones y los criterios de la demo.

---

## 1. Estado actual

El backend pasó de esqueleto a **implementación casi completa** del contrato §2 a §9, con 45 pruebas.

| Área | Estado | Dónde |
|---|---|---|
| §2 Autenticación PWA (token, renovar, salir, `me`) | ✅ | `apps/cuentas/views.py` |
| `token_expirado` / `sesion_expirada` | ✅ | `apps/telegram/autenticacion.py` (`AutenticacionJWT`) |
| §2.3 Bot (`X-Service-Key` + chat vinculado, `403 no_vinculado`) | ✅ | `apps/telegram/autenticacion.py`, `apps/cuentas/perfil.py` |
| §2.4 Permisos (`SoloPersona`, `PersonaOBotVinculado`, `SoloBot`, `Cualquiera`) | ✅ | `apps/cuentas/permisos.py` |
| Usuario de Django de Valeria con `DEMO_PASSWORD` | ✅ | `cargar_semilla` |
| §4 Catálogos | ✅ | `apps/cuentas/views.py` |
| §5 Gestión del dinero (8 endpoints) | ✅ con diferencias (A2, A3) | `apps/gestion/views.py`, consultas de `db/consultas/consultas.sql` |
| §6 Destinatarios | ✅ | `apps/cuentas/destinatarios.py` |
| §7 Envíos (cotizar, evaluar, propósito, confirmar, esperar, parcial, cancelar, detalle, pausados) | ✅ con diferencias (A1, A5, A6, A7) | `apps/envios/servicios.py` |
| Motor de riesgo `reglas-v1` (R1 a R11) | ✅ con diferencias de diseño (A4) | `apps/riesgo/reglas.py`, `perfil.py` |
| §8 Telegram (vincular, estado, confirmar, desvincular, avisos) | ✅ | `apps/telegram/` |
| §9 IA (interpretar, analizar estafa, **9.3 interpretar-envío y 9.4 asistente, nuevos**) | ✅ | `apps/ia/` |
| Pruebas con base de datos | ✅ | `config/test_runner.py` (aplica el esquema y la semilla; corre como administrador) |
| Integraciones externas (CriptoYa, ExchangeRate-API, DolarApi, TRM, BrasilAPI, Nager.Date) | ⚠️ Nuevo, fuera del diseño (A1) | `apps/proveedor/` |

---

## 2. Diferencias contra las decisiones y el contrato

| # | Diferencia | Impacto | Gravedad |
|---|---|---|---|
| **A1** | **Tasas en vivo dentro de `tasa_cambio`.** Cotizar o evaluar inserta la tasa en vivo **de la moneda del destinatario** con `vigente_desde = ahora`. `v_tasa_vigente` toma la fila más reciente (D1), así que mientras la fecha sea anterior al último punto de la serie (30-11-2026) no cambia nada. **Desde el 1-12, cotizar a un destinatario en Argentina cambia el saldo total (3.105,36) y el rendimiento (+21,95 %)**; con otras monedas cambia la tasa que se usa para ellas. Además `obtener_tasa` filtra por `vigente_desde <= now()`, contra D1. Hallazgo del paso 1.1 (`backend/PENDIENTES.md`, "Fase 1 del plan de ajustes") | Contradice D1 y vuelve la demo dependiente de la fecha y del país del envío. `reiniciar_demo.sh` lo arregla solo hasta la siguiente cotización | 🔴 Alta si la demo es desde el 1-12; 🟠 si no |
| **A2** | **Mes por defecto = mes del calendario** (`mes_param`). Si la demo es en diciembre, resumen, gasto y alertas salen en cero | Demo con pantallas vacías | 🔴 Alta |
| **A3** | **`NUM_PROXIES` no está configurado.** El límite de 5 intentos por minuto (y el de IA, 30/min) cuenta la IP de Caddy: todas las personas comparten el contador | Un usuario bloquea a todos; en la demo, varios intentos fallidos dejan a todos fuera un minuto | 🟠 Media |
| **A4** | **El motor `reglas-v1` no es el diseño acordado.** Cambió la numeración, los puntos y el umbral de medio (30, no 40); agregó R6/R7 (patrones y urgencia en el mensaje), que mejoran el diseño. **Faltan tres protecciones**: el piso (menos de 20 USD siempre es bajo), el tope (alto solo con destinatario nuevo o dispositivo nuevo) y la regla del saldo (más del 70 % del saldo) | Sin el tope, un envío a Mamá puede llegar a alto; sin el piso, envíos chicos generan fricción. La especificación (`docs/motor_riesgo.md`) no existe y el entrenamiento no tiene un contrato escrito | 🟠 Media |
| **A5** | **D6: operaciones y asientos con el ORM**, no con `fn_registrar_operacion`. La integridad la sigue garantizando el trigger, `confirmar` bloquea la fila (`select_for_update`) y la idempotencia cumple las reglas. Falta el reintento único ante `UniqueViolation` | Funciona; es una desviación documentada en `PENDIENTES.md` | 🟢 Baja: aceptar y corregir D6 |
| **A6** | **Avisos de Telegram dentro de la transacción.** `notificar_envio_entregado` corre antes del commit, con la fila bloqueada | Si algo falla después del aviso, la persona recibe "entregado" de un envío que se revirtió; además una llamada lenta a Telegram retiene el bloqueo | 🟠 Media |
| **A7** | **Cancelar para recotizar cuenta como "estafa evitada".** La PWA cancela el pendiente al actualizar la cotización; el backend responde `estafa_evitada: true` si el nivel era medio o alto | Métrica inflada en la demo | 🟢 Baja |
| **A8** | **`alias` en `GET /api/envios?estado=pausada`.** El backend y la PWA usan `alias`; la tabla y el resto del contrato usan `nombre` (B6) | Inconsistencia de contrato; hoy funciona porque los dos usan lo mismo | 🟢 Baja |
| **A9** | **`float()` en respuestas** (`monto_origen` en pausados y otros). CLAUDE.md: "nunca float" | Riesgo de redondeo; con `COERCE_DECIMAL_TO_STRING=False` basta con devolver `Decimal` | 🟢 Baja |
| **A10** | **9.3 y 9.4 (borrador de envío y asistente)** se agregaron al contrato. Tienen buenas salvaguardas (el backend valida el borrador, la IA no cita cifras ni confirma, una cuenta pegada desde el portapapeles suma R9). Pero **el texto del mensaje original no llega a `evaluar`**: R6 (patrón de estafa) y R7 (urgencia) no se aplican al envío que nace de un mensaje | El caso típico de estafa ("envía a esta cuenta") pasa por la evaluación sin sus dos señales más fuertes | 🟠 Media |
| **A11** | **Código sin uso:** `PaisesView` y `MercadoView` no tienen ruta (`apps/proveedor/urls.py` está vacío). `recargar()` (recarga desde fuera) no la usa ningún endpoint | Ruido; confunde al revisar | 🟢 Baja |
| **A12** | **Faltan pruebas de requisitos clave:** no hay pruebas de autenticación (cookie, rotación, `X-Requested-With`, 429), de gestión contra las cifras de la §12, ni de Telegram | Los criterios de la demo no están verificados | 🟠 Media |

---

## 3. Ajustes, en orden

Cada ajuste: pruebas en verde (`DATABASE_URL="$DATABASE_ADMIN_URL" python manage.py test apps`), commit pequeño y
detenerse.

### A1. Tasas de la demo deterministas (🔴)
- Las tasas en vivo **no se escriben** en `mandale.tasa_cambio`. Se quedan en la caché del proveedor.
- Saldo, rendimiento y serie (`/api/me/*`) usan solo `tasa_vigente` / `v_tasa_vigente` (D1), sin `vigente_desde <= now()`.
- Cotización: nueva variable `TASAS_EN_VIVO` (por defecto `false`). Con `false`, la cotización usa la tasa de la base
  (BOB 6,96, como el contrato). Con `true`, usa la cadena en vivo y muestra la fuente, **sin guardarla**.
- Agregar `TASAS_EN_VIVO` e `INTEGRACIONES_OFFLINE` a `infra/env/app.env.example` con su explicación.
- Cambiar la prueba de `apps/proveedor/tests.py` que hoy exige que la tasa en vivo se guarde.
- **Pruebas (ya escritas en el paso 1.1, `d1c16db`):** (1) cotizar con el mercado simulado no inserta filas en
  `tasa_cambio`; (2) con el reloj en el 5-12-2026, cotizar a un destinatario en ARS no cambia `GET /api/me/saldo`
  (3.105,36) ni `GET /api/me/rendimiento` (+21,95 %).

### A2. Mes por defecto (🔴)
- Sin `mes`: el mes de la operación completada más reciente de la persona (consulta nueva `ultimo_mes_con_movimientos`
  en `db/consultas/consultas.sql`, con su prueba en `db/tests/`). Sin operaciones: el mes actual.
- Aplica a `resumen`, `gasto-por-categoria` y `alertas`. Actualizar el contrato §5.2 ("por defecto, el último mes con
  movimientos").
- **Prueba:** con el reloj en diciembre de 2026, `GET /api/me/resumen` sin `mes` devuelve noviembre (2.400 / 400 / 610).

### A3. Límites por IP real (🟠)
- `REST_FRAMEWORK["NUM_PROXIES"] = 1` (Caddy es el único proxy).
- **Prueba:** dos IP distintas (`HTTP_X_FORWARDED_FOR`) no comparten el límite de `auth`.

### A4. Motor de riesgo: especificación y protecciones (🟠)
Responsable de la especificación: IA y datos. El backend aplica los cambios en `reglas.py`.
- **`docs/motor_riesgo.md`** documenta `reglas-v1` **tal como está implementado** (numeración, puntos, umbrales 30/70,
  R6/R7 y `FEATURES` del modelo). Esa es la versión oficial; la tabla anterior del diseño queda reemplazada.
- Agregar las tres protecciones que faltan, como reglas de nivel (no suman puntos):
  1. **Piso:** monto < 20 USD → siempre `bajo`.
  2. **Tope:** si el destinatario es conocido **y** el dispositivo es conocido → como máximo `medio`.
  3. **Saldo:** monto > 70 % del saldo USD → +10 (regla nueva R12, con su frase).
- `reglas-v2` en `VERSION_REGLAS` cuando cambien los puntos.
- **Pruebas:** los 2 casos de la §12 (0 bajo, 85 alto) siguen igual; 15 USD con señales → bajo; 600 USD a Mamá desde
  un dispositivo conocido → no pasa de medio.

### A5. Aceptar el camino del ORM para el dinero (🟢)
- **Decisión propuesta:** se acepta `apps/operaciones/servicios.py` como única puerta (ORM + trigger), en vez de
  `fn_registrar_operacion`. Actualizar D6 en `docs/DECISIONES.md` y `db/PLAN.md` (la función queda para cargas y pruebas).
- Agregar el reintento único ante `IntegrityError` de `uq_operacion_idempotencia` en `evaluar` y `parcial`.
- Regla que se mantiene: nunca `ON CONFLICT` sobre `asiento`, nunca `UPDATE` ni `DELETE` de asientos.
- **Prueba:** dos `evaluar` simultáneos con la misma clave devuelven la misma operación.

### A6. Avisos después del commit (🟠)
- `avisos.notificar_envio_entregado` con `transaction.on_commit(...)`.
- **Prueba:** si el envío se revierte, no se crea `notificacion` ni se llama a Telegram.

### A7. Motivo al cancelar (🟢)
- `POST /api/envios/{id}/cancelar` acepta `{"motivo": "persona" | "recotizar"}` (opcional, por defecto `persona`).
  `estafa_evitada` solo es `true` con `persona` y nivel medio o alto. La PWA envía `recotizar` al actualizar la cotización.
- Agregar el campo al contrato §7.8 (campo opcional: permitido sin acuerdo previo).

### A8. `alias` → `nombre` (🟢)
- En `GET /api/envios?estado=pausada`: devolver `nombre` **y** `alias` durante una versión, cambiar la PWA a `nombre`
  y después quitar `alias`. Corregir el contrato §7.10.

### A9. Sin `float` (🟢)
- Reemplazar `float(...)` por `Decimal` en las respuestas (`grep -rn "float(" apps/`). En `perfil.py`, el `float` para
  el modelo sí es correcto (XGBoost lo necesita).

### A10. El mensaje original llega a la evaluación (🟠)
- Cuando el envío nace de un borrador (§9.3 o §9.4), la PWA envía en `evaluar` un campo opcional `origen` (`"mensaje"` o
  `"asistente"`) y el texto original en `mensaje_origen` (máx. 4.000, no se guarda).
- `evaluar` corre R6 y R7 sobre `mensaje_origen` además de `mensaje`; con `origen = "mensaje"` se pregunta el propósito
  y se sugiere `pedido_por_mensaje`.
- Agregar los dos campos al contrato §7.3.
- **Prueba:** un borrador desde "Hola mamá, cambié de número, mándame 300 urgente a esta cuenta…" sale como alto, con
  las frases de R6 y R7.

### A11. Limpieza (🟢)
- Exponer `PaisesView` y `MercadoView` con su ruta y su sección en el contrato, o borrarlos. Lo mismo con `recargar()`.

### A12. Pruebas de los criterios de la demo (🟠)
- Autenticación: refresh nunca en el cuerpo; rotación (la segunda renovación con la misma cookie → `401`); sin
  `X-Requested-With` → `403`; sexto intento → `429`; acceso vencido → `401 token_expirado`.
- Gestión: una prueba por fila de la §12 del contrato.
- Telegram: un vínculo nuevo desactiva el anterior (D4); el token en texto no aparece en la base.
- Bot: `403 prohibido` en `evaluar`, `confirmar` y `cancelar`.
- Revisión final: `/api/schema` coincide con el contrato; prueba de punta a punta con `reiniciar_demo.sh`.

---

## 4. Dependencias

| Ajuste | Necesita | De quién |
|---|---|---|
| A2 | Consulta `ultimo_mes_con_movimientos` | db |
| A4 | `docs/motor_riesgo.md` | IA y datos |
| A5 | Cambio de D6 en `DECISIONES.md` | Equipo |
| A7, A8, A10 | Cambios en la PWA | Frontend |
| R11 (modelo) | `ml/entrenar.py` con las 7 `FEATURES` de `apps/riesgo/perfil.py` y `riesgo.joblib` | IA y datos |

## 5. Definición de terminado

- Las cifras de la §12 salen iguales por la PWA y por el bot, **aunque alguien haya cotizado antes** (A1) y en cualquier
  mes del calendario (A2).
- Los 2 casos de riesgo de la §12 y los 3 de las protecciones (A4) en verde.
- Ningún `float` en dinero, ningún asiento por fuera de `apps/operaciones/servicios.py`, ningún aviso antes del commit.
- `backend/PENDIENTES.md` sin pendientes abiertos o con su pregunta.

---

## 6. Orden de ejecución

Primero se escriben las pruebas que demuestran el problema; después se corrige. Así cada ajuste deja evidencia.

### Fase 1: cifras confiables (antes de cualquier ensayo de la demo)

| Paso | Ajuste | Por qué primero |
|---|---|---|
| 1.1 | A12 (parte de gestión): una prueba por fila de la §12 del contrato | Debe fallar con A1 y A2 sin corregir: es la red de seguridad del resto |
| 1.2 | A1: tasas deterministas | Rompe saldo y rendimiento |
| 1.3 | A2: mes por defecto | Rompe resumen, gasto y alertas fuera de noviembre |
| 1.4 | A3: `NUM_PROXIES = 1` | Una línea; evita bloquear a todos en la demo |

**Salida de la fase:** las pruebas de la §12 en verde, incluso después de cotizar y con el reloj en diciembre.

### Fase 2: antifraude correcto

| Paso | Ajuste | Depende de |
|---|---|---|
| 2.1 | A6: avisos con `on_commit` | — |
| 2.2 | A4: piso, tope y regla de saldo | `docs/motor_riesgo.md` (IA y datos) |
| 2.3 | A10: mensaje original en `evaluar` | Cambio en la PWA (enviar `origen` y `mensaje_origen`) |
| 2.4 | A7: motivo al cancelar | Cambio en la PWA (`motivo: "recotizar"`) |

**Salida de la fase:** los 2 casos de riesgo de la §12, los 3 de las protecciones y el caso del borrador con
"cambié de número… urgente" en verde.

### Fase 3: consistencia y limpieza

| Paso | Ajuste |
|---|---|
| 3.1 | A5: reintento ante `IntegrityError` y actualizar D6 |
| 3.2 | A8: `alias` → `nombre` (con la PWA) |
| 3.3 | A9: sin `float` en respuestas |
| 3.4 | A11: rutas o borrado del código sin uso |
| 3.5 | A12 (resto): autenticación, Telegram, bot sin permisos de envío, `/api/schema` contra el contrato |

**Salida de la fase:** la definición de terminado de la sección 5.

### Coordinación con la PWA

Los ajustes A7, A8 y A10 cambian lo que envía o lee la PWA. Orden seguro: el backend acepta el campo nuevo
(opcional) → la PWA lo usa → el backend quita lo viejo (solo en A8). Ningún paso rompe la versión anterior.

---

## 7. Prompts para el agente

**Inicio**
```
Lee CLAUDE.md, docs/DECISIONES.md, docs/contratos_api.md y backend/PLAN.md.
Ejecuta solo el paso 1.1 de la sección 6 (pruebas de la §12 del contrato). Deben fallar donde A1 o A2
lo expliquen; anota en backend/PENDIENTES.md cuáles fallan y por qué. No corrijas nada todavía.
Corre las pruebas, haz un commit pequeño y detente.
```

**Siguiente paso**
```
Continúa con el siguiente paso de backend/PLAN.md, sección 6. Antes de cambiar código, escribe la prueba
que lo demuestra. No cambies tablas ni columnas de db/ sin que el plan lo diga (si hace falta una consulta
nueva, va en db/consultas/consultas.sql con su prueba en db/tests/). Pruebas en verde, commit pequeño, detente.
```

**Si algo no está definido**
```
No inventes la regla. Anótala en backend/PENDIENTES.md con una pregunta concreta y las opciones,
y detente.
```

**Revisión al terminar una fase**
```
Revisa la fase completa contra su "Salida de la fase" en backend/PLAN.md. Lista cada criterio con su
evidencia (prueba o comando). Si alguno no se cumple, dilo; no lo marques como hecho.
```
