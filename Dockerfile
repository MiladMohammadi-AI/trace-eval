FROM node:26-alpine AS dashboard
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml requirements.lock README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir -c requirements.lock . \
    && useradd --create-home --uid 10001 traceeval \
    && mkdir /data && chown traceeval /data
COPY configs ./configs
COPY datasets ./datasets
COPY --from=dashboard /build/dist ./frontend/dist
USER traceeval
ENV TRACEEVAL_DB=/data/traceeval.db
VOLUME /data
EXPOSE 8321
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8321/healthz')"]
CMD ["traceeval", "serve", "--host", "0.0.0.0"]
