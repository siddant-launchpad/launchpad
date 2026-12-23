# The base image of every service: Python and the packages both templates use. Built and signed by base.yml.
# Services name it by digest, so all of them share one package layer and a launch downloads only the service's own code.
# After a change here or in a requirements.txt: let base.yml build it, then put the new digest in shared/Dockerfile.
FROM python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
ENV PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH
COPY python-api/requirements.txt /base/api.txt
COPY python-worker/requirements.txt /base/worker.txt
RUN python -m venv /venv && pip install --no-cache-dir -r /base/api.txt -r /base/worker.txt
