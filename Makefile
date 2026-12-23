SHELL := /bin/bash
# The cluster belongs to Self-Heal (~/Desktop/Self-Heal). Launchpad only adds to it and never deletes it.
NODE  := self-heal-control-plane
K     := kubectl --context kind-self-heal
URL   := http://launchpad.localhost

.PHONY: up status test templates chart backend web stop

up: ## Start the shared cluster if it is stopped, then hand Launchpad to Argo CD. Safe to run twice
	@docker container inspect $(NODE) >/dev/null 2>&1 || \
	  { echo "No Self-Heal cluster. Create it first: cd ../Self-Heal && make up && make gitops"; exit 1; }
	@docker start $(NODE) >/dev/null
	@for i in {1..60}; do $(K) get --raw /readyz >/dev/null 2>&1 && break; sleep 2; done
	$(K) wait --for=condition=Ready node/$(NODE) --timeout=120s
	$(K) -n argocd rollout status deploy/argocd-repo-server --timeout=180s
	$(K) apply -f infra/argocd/bootstrap.yaml
	@echo "Waiting for $(URL) (the first run downloads images)"
	@for i in {1..60}; do curl -fsS -m 3 -o /dev/null $(URL) 2>/dev/null && { echo "Ready: $(URL)"; exit 0; }; sleep 5; done; \
	  echo "Not reachable after 5 minutes. Run: make status"; exit 1

status: ## Apps (Self-Heal's too), pods that are not running, free RAM and the website
	@$(K) -n argocd get applications -o custom-columns=APP:.metadata.name,PROJECT:.spec.project,SYNC:.status.sync.status,HEALTH:.status.health.status
	@echo; $(K) get pods -A --field-selector=status.phase!=Running,status.phase!=Succeeded
	@awk '/MemAvailable/ {printf "RAM available: %.1f GB%s\n", $$2/1048576, ($$2 < 3145728 ? "  <- below the 3 GB floor" : "")}' /proc/meminfo
	@curl -sS -m 5 -o /dev/null -w '$(URL): HTTP %{http_code}\n' $(URL) || true

test: templates chart backend web ## All offline checks
	terraform fmt -check -recursive infra
	terraform -chdir=infra/github init -backend=false -input=false >/dev/null
	terraform -chdir=infra/github validate

.venv/ready: templates/shared/requirements-dev.txt templates/python-api/requirements.txt templates/python-worker/requirements.txt
	python3 -m venv .venv
	cat templates/*/requirements*.txt | grep -v '^-r' | sort -u > .venv/requirements.txt
	.venv/bin/pip install -q -r .venv/requirements.txt
	@touch $@

templates: .venv/ready ## Render both templates like real services, then run their lint and tests
	@set -e; out=$$(mktemp -d); for t in python-api python-worker; do echo "== $$t"; \
	  templates/render.sh $$t demo $$out/$$t; cd $$out/$$t; $(CURDIR)/.venv/bin/ruff check .; \
	  $(CURDIR)/.venv/bin/pytest -q -W ignore; cd $(CURDIR); done

chart: ## Lint and render the service chart for both kinds
	@set -e; for k in api worker; do helm lint --strict charts/service -f charts/service/ci/$$k.yaml; \
	  helm template demo charts/service -n svc-demo -f charts/service/ci/$$k.yaml >/dev/null; done

backend/.venv/ready: backend/requirements.txt backend/requirements-dev.txt
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
	@touch $@

backend: backend/.venv/ready ## Lint and test the backend. Starts a small Postgres in Docker and leaves it running for next time
	@docker start launchpad-test-db >/dev/null 2>&1 || docker run -d --name launchpad-test-db -p 127.0.0.1:55432:5432 \
	  -e POSTGRES_USER=launchpad -e POSTGRES_PASSWORD=test --tmpfs /var/lib/postgresql \
	  $$(awk '/image: postgres/ {print $$2}' charts/service/values.yaml) -c fsync=off >/dev/null
	@for i in {1..30}; do docker exec launchpad-test-db pg_isready -q -h 127.0.0.1 -U launchpad && break; sleep 1; done
	cd backend && .venv/bin/ruff check . && .venv/bin/pytest -q -n auto

web/node_modules/.ready: web/package-lock.json
	cd web && npm ci --no-fund --no-audit
	@touch $@

web: web/node_modules/.ready ## Type-check, test and build the website
	cd web && npm test && npm run build

stop: ## Pause the whole cluster to free RAM. This pauses Self-Heal too. Data is kept; `make up` resumes
	docker stop $(NODE)
