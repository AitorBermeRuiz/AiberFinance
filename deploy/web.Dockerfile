# The web app's image: the built app behind nginx, which forwards /api to the service.
# Built from the repo root: deploy/compose.yaml names both.

# The version in web/.nvmrc: a test in scripts/ holds the two together.
FROM node:26.8.2-slim AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# This nginx runs without root and listens on 8080.
FROM nginxinc/nginx-unprivileged:stable-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
