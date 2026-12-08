FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_API_BASE_URL=/api/v1
ARG VITE_USE_MOCK=false
ARG VITE_APP_TITLE=面向行业数据的智能实体挖掘与关系建模系统
ARG VITE_POLL_INTERVAL_MS=5000
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_USE_MOCK=${VITE_USE_MOCK} \
    VITE_APP_TITLE=${VITE_APP_TITLE} \
    VITE_POLL_INTERVAL_MS=${VITE_POLL_INTERVAL_MS}
RUN test "$VITE_USE_MOCK" = "false" && npm run build

FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1
