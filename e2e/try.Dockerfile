# `make try`: the real website, API and worker, with the stand-ins of the tests for GitHub and the cluster. Never published.
FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web .
RUN npm run build

FROM python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
ENV PYTHONUNBUFFERED=1 HOME=/tmp
COPY backend/requirements.txt backend/requirements-dev.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements-dev.txt
COPY templates /srv/templates
COPY --from=web /web/dist /srv/web/dist
COPY backend /srv/backend
COPY e2e/stage.py /srv/e2e/
WORKDIR /srv/backend
USER 10001:10001
CMD ["python", "../e2e/stage.py"]
