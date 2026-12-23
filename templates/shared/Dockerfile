ARG PYTHON=python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76

# Same packages, same layer: with fixed file times, the laptop downloads this layer once and not for every service
FROM ${PYTHON} AS build
ENV SOURCE_DATE_EPOCH=0 PYTHONHASHSEED=0
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt && find /venv -exec touch -hd @0 {} +

FROM ${PYTHON}
ENV PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH PROMETHEUS_DISABLE_CREATED_SERIES=true
COPY --from=build /venv /venv
WORKDIR /srv
COPY . .
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
