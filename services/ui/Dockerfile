FROM node:22.22.1-alpine@sha256:8094c002d08262dba12645a3b4a15cd6cd627d30bc782f53229a2ec13ee22a00 AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci
COPY services/ui/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY services/ui/runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
EXPOSE 8080
