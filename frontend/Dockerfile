# Etapa 1: compilar la PWA
FROM node:22-alpine AS build
WORKDIR /web
# package-lock.json es obligatorio para builds reproducibles (npm ci).
# Mientras no exista en el repo, se usa npm install como respaldo.
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY . .
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL
# Pista de acceso para el jurado; llega como build-arg desde infra/desplegar.sh.
# Vacío = la pantalla de acceso no muestra ninguna contraseña.
ARG VITE_DEMO_PASSWORD=
ENV VITE_DEMO_PASSWORD=$VITE_DEMO_PASSWORD
# Dispositivo fijo de la demo, ya sembrado como confiable en la base.
ARG VITE_DISPOSITIVO_DEMO=
ENV VITE_DISPOSITIVO_DEMO=$VITE_DISPOSITIVO_DEMO
RUN npm run build

# Etapa 2: servir con Caddy
FROM caddy:2-alpine
COPY --from=build /web/dist /srv
