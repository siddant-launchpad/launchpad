# One image for the website, the API and the worker. Build from the repo root: docker build -f backend/Dockerfile .
ARG PYTHON=python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76

FROM ghcr.io/sigstore/cosign/cosign:v3.1.7@sha256:14c59b6bf8c81a92558aef3628978860e0ca4997797cff8d1bb363d61266134d AS cosign
FROM bitnami/sealed-secrets-kubeseal:0.41.2@sha256:6697225a70537d94061b56e6a138ba9ca26307a702f827dac0a77b0a007bc84f AS kubeseal

FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web .
RUN npm run build

FROM ${PYTHON} AS build
RUN python -m venv /venv
COPY backend/requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM ${PYTHON}
ENV PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH HOME=/tmp
COPY --from=cosign /ko-app/cosign /usr/local/bin/cosign
COPY --from=kubeseal /usr/local/bin/kubeseal /usr/local/bin/kubeseal
COPY --from=build /venv /venv
COPY templates /srv/templates
COPY --from=web /web/dist /srv/web/dist
COPY backend /srv/backend
WORKDIR /srv/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]
