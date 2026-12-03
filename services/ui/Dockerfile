FROM node:22.22.1-alpine@sha256:8094c002d08262dba12645a3b4a15cd6cd627d30bc782f53229a2ec13ee22a00 AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci
COPY services/ui/ ./
RUN npm run build

FROM nginx/nginx-unprivileged:1.30.8-alpine3.24@sha256:00dd7b9d89a7683b2681184cbaa9535aa98d93d3a138ddd9ad323a16f000e35c
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY services/ui/runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
EXPOSE 8080
