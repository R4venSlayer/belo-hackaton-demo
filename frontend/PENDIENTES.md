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
