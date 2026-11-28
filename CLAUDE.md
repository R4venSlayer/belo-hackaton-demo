# Mándale – instrucciones para agentes

- Prototipo de hackatón con datos simulados. No hay usuarios reales.
- Cada área tiene su plan: db/PLAN.md, bot/PLAN.md. Síguelo hito por hito y detente al terminar cada uno.
- No inventes endpoints, tablas ni columnas: usa docs/contratos_api.md y docs/modelo_datos.md.
- Montos NUMERIC(20,6) / Decimal, nunca float. Fechas en UTC.
- Ningún secreto en el repositorio; usa .env (hay un .env.example).
- Autenticación: OAuth2 con JWT (docs/contratos_api.md, sección 2). El token de acceso solo en memoria; nunca en localStorage ni sessionStorage.
- Textos para usuarios en español neutro latinoamericano.
- Cada cambio termina con pruebas en verde y un commit pequeño.
- Si algo no está definido, anótalo en el PENDIENTES.md de la carpeta y pregunta.
