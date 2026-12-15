# syntax=docker/dockerfile:1

# Frontend image: the built screens behind nginx, which also passes /api on to the backend service.
#
# Build (from the repository root):
#   docker build -t lv-frontend:dev frontend
#
# Published for linux/amd64 and linux/arm64. The build stage always runs on the builder's own platform
# (the files it makes are the same for every platform), so only the small nginx stage differs.

ARG NODE_IMAGE=node:22-alpine
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.29-alpine


# --- build: the static files, from package-lock.json only ----------------------------
FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .
RUN npm run build


# --- serve: nginx as an unprivileged user (uid 101), on port 8080 ---------------------
FROM ${NGINX_IMAGE}
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.inc /etc/nginx/security-headers.inc
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
