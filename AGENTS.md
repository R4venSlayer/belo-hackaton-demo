# Mándale – instrucciones para agentes

- Prototipo de hackatón con datos simulados. No hay usuarios reales.
- Cada área tiene su plan: db/PLAN.md, bot/PLAN.md. Síguelo hito por hito y detente al terminar cada uno.
- No inventes endpoints, tablas ni columnas: usa docs/contratos_api.md y docs/modelo_datos.md.
- Montos NUMERIC(20,6) / Decimal, nunca float. Fechas en UTC.
- Ningún secreto en el repositorio; usa un archivo por servicio en infra/env/ (ejemplos en infra/env/*.env.example).
- Decisiones vigentes: docs/DECISIONES.md (manda sobre los planes hasta que se actualicen).
- Autenticación: OAuth2 con JWT (docs/contratos_api.md, sección 2). El token de acceso solo en memoria; nunca en localStorage ni sessionStorage.
- Textos para usuarios en español neutro latinoamericano.
- Cada cambio termina con pruebas en verde y un commit pequeño.
- Si algo no está definido, anótalo en el PENDIENTES.md de la carpeta y pregunta.
