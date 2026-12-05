# The website, built here so the server needs no Node, then served by Caddy.
# Built from the repository root by docker-compose.prod.yml.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Vite writes these into the built files, so they are needed at build time, not at run time.
ARG VITE_API_URL
ARG VITE_GOOGLE_CLIENT_ID=""
ENV VITE_API_URL=$VITE_API_URL VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID
RUN npm run build

FROM caddy:2-alpine
COPY deploy/vultr/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
