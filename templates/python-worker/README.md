# __SERVICE__

A background worker created with [Launchpad](https://github.com/siddant-launchpad/launchpad). Your code goes in `handle()` in `main.py`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
docker run -d --rm -p 127.0.0.1:6379:6379 valkey/valkey:9-alpine
.venv/bin/uvicorn main:app --reload
curl -X POST localhost:8000/jobs -H 'Content-Type: application/json' -d '{"order": 1}'
```

Push to `main` to release. The build tests, scans and signs the image, and attaches a signed list of its packages (SBOM).

- Other services add jobs with `POST http://__SERVICE__.svc-__SERVICE__:8000/jobs`.
- **A job can run twice** (after a crash, for example), so make `handle()` safe to repeat.
- A job that fails three times, or that can't be read, moves to the `failed` list in Valkey and stays there.
