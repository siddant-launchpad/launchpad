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

# Same tools and packages, same layers: with fixed file times, a release downloads only what changed.
# shortcut: Docker packs /venv in one of two orders, depending on the build machine, so 31 MB may come again; use a
# base image like the services do when that hurts. `make prefetch` before a deploy covers it.
# /tools and not /usr/local/bin, because copying into an existing folder puts that folder's new time in the layer
FROM ${PYTHON} AS build
ENV SOURCE_DATE_EPOCH=0 PYTHONHASHSEED=0
COPY --from=cosign /ko-app/cosign /tools/
COPY --from=kubeseal /usr/local/bin/kubeseal /tools/
RUN python -m venv /venv
COPY backend/requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt && find /venv /tools -exec touch -hd @0 {} +

FROM ${PYTHON}
ENV PYTHONUNBUFFERED=1 PATH=/venv/bin:/tools:$PATH HOME=/tmp
COPY --from=build /tools /tools
COPY --from=build /venv /venv
COPY templates /srv/templates
COPY --from=web /web/dist /srv/web/dist
COPY backend /srv/backend
WORKDIR /srv/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]
