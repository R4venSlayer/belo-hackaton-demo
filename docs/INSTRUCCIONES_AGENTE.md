# Cómo trabajar con el agente de IA en Mándale

> Guía para el equipo: cómo preparar el repositorio y qué prompts darle al agente de
> programación (Claude Code, Cursor, Codex u otro) para ejecutar los planes de trabajo.
> Sirve para la base de datos (`db/PLAN.md`) y para el bot (`bot/PLAN.md`).

---

## 1. Preparar el repositorio

Coloca los documentos donde el agente los pueda leer:

| Archivo | Ubicación |
|---|---|
| Modelo de datos | `docs/modelo_datos.md` |
| Plan de la base de datos | `db/PLAN.md` |
| Plan del bot | `bot/PLAN.md` |
| Contenedores | `infra/CONTENEDORES.md` |
| Instrucciones permanentes | `CLAUDE.md` en la raíz (o `AGENTS.md` en Cursor y Codex) |
| Generador de datos | `ml/generar_datos.py` |

Crea también, vacíos, `db/PENDIENTES.md` y `bot/PENDIENTES.md`.

### Contenido de `CLAUDE.md` / `AGENTS.md`

El agente lo lee en cada sesión, así que no hay que repetir estas reglas en cada prompt.

```
# Mándale – instrucciones para agentes

- Prototipo de hackatón con datos simulados. No hay usuarios reales.
- Cada área tiene su plan: db/PLAN.md, bot/PLAN.md. Síguelo hito por hito y detente al terminar cada uno.
- No inventes endpoints, tablas ni columnas: usa los contratos y docs/modelo_datos.md.
- Montos NUMERIC(20,6) / Decimal, nunca float. Fechas en UTC.
- Ningún secreto en el repositorio; usa un archivo por servicio en infra/env/ (ejemplos en infra/env/*.env.example).
- Decisiones vigentes: docs/DECISIONES.md (manda sobre los planes hasta que se actualicen).
- Textos para usuarios en español neutro latinoamericano.
- Cada cambio termina con pruebas en verde y un commit pequeño.
- Si algo no está definido, anótalo en el PENDIENTES.md de la carpeta y pregunta.
```

---

## 2. Flujo de trabajo

```
Prompt inicial → el agente resume y pregunta → confirmas
      ↓
Hito 1 → pruebas + commit → el agente se detiene → revisas
      ↓
Hito 2 → ... (se repite)
      ↓
Revisión final → corriges lo que falte
```

**Regla de oro:** un hito a la vez, y revisas antes de pasar al siguiente. Si se le pide todo de una vez, los errores de los primeros hitos se arrastran a los demás.

---

## 3. Prompts para la base de datos (`db/PLAN.md`)

### 3.1 Prompt inicial

```
Vas a implementar la base de datos PostgreSQL del proyecto Mándale.

Antes de escribir código, lee completos estos archivos:
- db/PLAN.md (tu plan de trabajo: reglas, hitos y criterios de aceptación)
- docs/modelo_datos.md (modelo de datos de referencia; si contradice el plan, gana este)
- infra/CONTENEDORES.md (cómo corre PostgreSQL en docker compose)

Después:
1. Resume en 5 a 10 líneas lo que entendiste del plan y lista tus dudas o
   contradicciones entre los documentos. No escribas código todavía.
2. Espera mi confirmación.

Cuando confirme, implementa SOLO el Hito 1. Al terminar:
- Ejecuta las pruebas del hito y muéstrame la salida completa.
- Lista los archivos creados o modificados.
- Anota en db/PENDIENTES.md cualquier decisión que tomaste y no estaba en el plan.
- Haz un commit con el mensaje "feat(db): hito 1 - base y referencia".
- Detente y espera mi revisión antes del Hito 2.

Reglas que no puedes romper:
- No inventes tablas ni columnas fuera de docs/modelo_datos.md.
- Montos en NUMERIC(20,6), fechas en TIMESTAMPTZ, nada de float.
- Ningún secreto en el código: todo por variables de entorno.
- No toques archivos fuera de db/ salvo que el plan lo indique.
```

### 3.2 Prompt para cada hito siguiente

```
Revisé el Hito N y está aprobado. Implementa el Hito N+1 de db/PLAN.md.

Al terminar: ejecuta las pruebas, muéstrame la salida, lista los archivos
cambiados, actualiza db/PENDIENTES.md, haz commit
"feat(db): hito N+1 - <nombre>" y detente.
```

### 3.3 Prompt de revisión final (después del hito 10)

```
Revisa toda la carpeta db/ contra db/PLAN.md y docs/modelo_datos.md:
1. Recorre la "Definición de terminado" (sección 11) y marca cada punto
   como cumplido o no, con evidencia (archivo o resultado de prueba).
2. Ejecuta todas las pruebas y db/herramientas/verificar.py con la semilla cargada.
3. Lista diferencias entre el esquema implementado y docs/modelo_datos.md.
No corrijas nada todavía: solo repórtame.
```

---

## 4. Prompts para el bot (`bot/PLAN.md`)

### 4.1 Prompt inicial

```
Vas a implementar el bot de Telegram del proyecto Mándale.

Antes de escribir código, lee completos:
- bot/PLAN.md (tu plan de trabajo: reglas, contratos, hitos y criterios de aceptación)
- infra/CONTENEDORES.md (cómo corre el bot en docker compose)

Después:
1. Resume en 5 a 10 líneas lo que entendiste y lista tus dudas. No escribas código todavía.
2. Espera mi confirmación.

Cuando confirme, implementa SOLO el Hito 1. Trabaja con USE_MOCK=true hasta que
yo te diga que el backend está listo. Al terminar:
- Ejecuta las pruebas y muéstrame la salida completa.
- Lista los archivos creados o modificados.
- Anota en bot/PENDIENTES.md las decisiones que no estaban en el plan.
- Haz commit "feat(bot): hito 1 - esqueleto" y detente.

Reglas que no puedes romper:
- El bot nunca mueve plata ni pide códigos o contraseñas.
- No inventes endpoints ni campos: usa solo los contratos de la sección 5 del plan.
- Las cifras siempre vienen del backend; el LLM no calcula números.
- Ningún secreto en el código.
```

### 4.2 Prompt para cada hito siguiente

```
Revisé el Hito N y está aprobado. Implementa el Hito N+1 de bot/PLAN.md.

Al terminar: ejecuta las pruebas, muéstrame la salida, lista los archivos
cambiados, actualiza bot/PENDIENTES.md, haz commit
"feat(bot): hito N+1 - <nombre>" y detente.
```

### 4.3 Cuando el backend esté listo

```
El backend ya responde en http://app:8000/api (ver /api/docs).
Cambia a USE_MOCK=false, ejecuta la escena de la demo de la sección 11 de
bot/PLAN.md contra el backend real y repórtame qué funciona y qué falla.
No corrijas nada del backend: si hay diferencias con los contratos, anótalas
en bot/PENDIENTES.md.
```

---

## 5. Prompts útiles en cualquier momento

### Corregir un problema

```
En el Hito N encontré esto: <problema concreto, con el error o el resultado esperado>.
Corrígelo sin cambiar lo que ya funciona, vuelve a correr TODAS las pruebas
(no solo las del hito) y muéstrame la salida.
```

### Cuando cambia un contrato o el modelo de datos

```
Actualicé docs/modelo_datos.md: <qué cambió>.
1. Dime qué archivos de <db|bot>/ se ven afectados.
2. Propón los cambios sin aplicarlos.
3. Espera mi confirmación.
```

### Cuando el agente se desvía

```
Detente. Eso no está en el plan (<qué hizo>). Revierte ese cambio,
vuelve a leer la sección <X> del plan y continúa solo con lo que pide.
```

### Retomar en una sesión nueva

```
Retomamos el trabajo en <db|bot>/. Lee el plan, <db|bot>/PENDIENTES.md y el
historial de commits (git log --oneline). Dime en qué hito vamos, qué quedó
pendiente y qué sigue. No escribas código hasta que confirme.
```

---

## 6. Qué revisar en cada entrega

| Revisión | Cómo |
|---|---|
| Las pruebas pasan de verdad | Pide la salida completa, no solo "pasaron" |
| No inventó nada | Compara tablas, columnas o endpoints con el modelo y los contratos |
| No hay secretos | `git diff` sin contraseñas, tokens ni claves |
| Commit pequeño y claro | Un hito por commit, con el mensaje acordado |
| Pendientes anotados | Las decisiones nuevas están en `PENDIENTES.md` |

**Puntos que requieren revisión más cuidadosa:**
- **Base de datos, hito 4 (triggers):** maneja los saldos. Verifica la prueba de concurrencia y la de saldo negativo.
- **Base de datos, hito 7 (carga de CSV):** confirma que los saldos cargados coinciden con los de los mockups.
- **Bot, hito 5 ("¿es estafa?"):** prueba con un mensaje normal además del de estafa, para ver que no marque todo como fraude.

---

## 7. Recomendaciones

- **Un hito por conversación** si la sesión se vuelve larga: el agente trabaja mejor con contexto limpio.
- **Ramas por área** (`db/hito-3`, `bot/hito-2`) y *pull request* a `main` cuando el hito esté aprobado.
- **Si cambia un contrato, primero se actualiza el documento** (`docs/modelo_datos.md` o el plan) y después se le pide el cambio al agente. Así todos los agentes del equipo trabajan con la misma versión.
- **No le pegues contraseñas ni tokens reales en el chat.** Usa `.env` y dile solo el nombre de la variable.
