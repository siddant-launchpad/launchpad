SHELL := /bin/bash
# The cluster belongs to Self-Heal (~/Desktop/Self-Heal). Launchpad only adds to it and never deletes it.
NODE  := self-heal-control-plane
K     := kubectl --context kind-self-heal
URL   := http://launchpad.localhost
GITOPS := ../launchpad-gitops

.PHONY: try try-stop up status test templates chart backend web test-db e2e policies login-secret prefetch grafana stop \
  cloud-test cloud-init cloud-up cloud-gitops cloud-start cloud-status cloud-down

PORT ?= 8020
TRY  := PORT=$(PORT) docker compose -f e2e/try.compose.yaml

try: ## Try Launchpad on this computer with nothing but Docker. GitHub and the cluster are simulated
	$(TRY) up --build --wait
	@echo; echo "Ready: http://localhost:$(PORT)   GitHub and the cluster are simulated. Stop and remove it: make try-stop"

try-stop: ## Remove everything `make try` started, its image and its data
	$(TRY) down --volumes --rmi local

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

test: templates chart backend web cloud-test ## All offline checks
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
	  helm template demo charts/service -n svc-demo -f charts/service/ci/$$k.yaml >/dev/null; \
	  helm template demo charts/service -n pre-demo-7 -f charts/service/ci/$$k.yaml --set preview=7 >/dev/null; \
	  helm template demo charts/service -n svc-demo -f charts/service/ci/$$k.yaml --set host=services.test >/dev/null; \
	  helm lint --strict charts/enrolment --set namespace=demo,name=app,kind=$$k,level=auto; done

backend/.venv/ready: backend/requirements.txt backend/requirements-dev.txt
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
	@touch $@

test-db:
	@docker start launchpad-test-db >/dev/null 2>&1 || docker run -d --name launchpad-test-db -p 127.0.0.1:55432:5432 \
	  -e POSTGRES_USER=launchpad -e POSTGRES_PASSWORD=test --tmpfs /var/lib/postgresql \
	  $$(awk '/image: postgres/ {print $$2}' charts/service/values.yaml) -c fsync=off >/dev/null
	@for i in {1..30}; do docker exec launchpad-test-db pg_isready -q -h 127.0.0.1 -U launchpad && break; sleep 1; done

backend: backend/.venv/ready test-db ## Lint and test the backend. Starts a small Postgres in Docker and leaves it running for next time
	cd backend && .venv/bin/ruff check . && .venv/bin/pytest -q -n auto

web/node_modules/.ready: web/package-lock.json
	cd web && npm ci --no-fund --no-audit
	@touch $@

web: web/node_modules/.ready ## Type-check, test and build the website
	cd web && npm test && npm run build

e2e/node_modules/.ready: e2e/package-lock.json
	cd e2e && npm ci --no-fund --no-audit
	@touch $@

# Uses the browser in BROWSER_PATH, or the one from `npx playwright install chromium`
e2e: backend/.venv/ready web/node_modules/.ready e2e/node_modules/.ready ## The main journey in a real browser: real website, API, worker and database. GitHub and the cluster are stand-ins
	$(MAKE) --no-print-directory test-db
	cd web && npm run -s build && npm run -s build:demo
	cd e2e && npx playwright test

policies: ## Ask the running cluster to accept good and bad pods. Nothing is created
	python3 infra/check-policies.py

login-secret: ## Seal the GitHub App's client secret into launchpad-gitops. Asks for it, never shows or stores it
	@read -rsp "Paste the client secret (it stays hidden), then Enter: " secret; echo; \
	  [[ $$secret =~ ^[0-9a-f]{40}$$ ]] || { echo "That is not a client secret: expected 40 characters, 0-9 and a-f. Nothing changed."; exit 1; }; \
	  printf %s "$$secret" | $(K) create secret generic launchpad-secrets -n launchpad --dry-run=client -o json --from-file=github-client-secret=/dev/stdin | \
	  kubeseal --context kind-self-heal --controller-namespace kube-system --controller-name sealed-secrets-controller --format yaml --merge-into $(GITOPS)/platform/launchpad/sealed-secret.yaml && \
	  echo "Sealed into $(GITOPS)/platform/launchpad/sealed-secret.yaml. Only this cluster can open it. Next: commit and push it."

prefetch: ## Slow connection? Download an image into the cluster before deploying it: make prefetch IMAGE=siddant-launchpad/launchpad@sha256:...
	python3 infra/prefetch.py $(IMAGE)

grafana: ## Open Self-Heal's Grafana on http://localhost:3000 until Ctrl+C. Every service has a dashboard "Launchpad: <name>"
	@echo 'User: admin. Password: kubectl --context kind-self-heal -n monitoring get secret grafana-admin -o jsonpath="{.data.admin-password}" | base64 -d'
	$(K) -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80

stop: ## Pause the whole cluster to free RAM. This pauses Self-Heal too. Data is kept; `make up` resumes
	docker stop $(NODE)

# ---- AWS, on Self-Heal's node there. Read docs/aws.md first: the order matters ----
TF_CLOUD := terraform -chdir=infra/aws
CLOUD_K  := kubectl --kubeconfig $(HOME)/.kube/self-heal-cloud.yaml --context self-heal-cloud

# Own data dir: after `cloud-up`, .terraform remembers the S3 backend and init would sign in to AWS
cloud-test: export TF_DATA_DIR := .terraform/offline
cloud-test: ## Check the AWS code offline (creates nothing, needs no AWS account)
	$(TF_CLOUD) init -backend=false -input=false >/dev/null
	$(TF_CLOUD) validate
	$(TF_CLOUD) test

cloud-init:
	acct=$$(aws sts get-caller-identity --query Account --output text) && \
	  $(TF_CLOUD) init -input=false -reconfigure -backend-config="bucket=self-heal-tfstate-$$acct"

cloud-up: cloud-init ## Create the two HTTPS addresses on AWS (shows the plan and asks first)
	$(TF_CLOUD) apply

cloud-gitops: ## Write what AWS runs to the branch `aws` of launchpad-gitops (shows the change and asks first). Also for updates
	hosts=$$($(TF_CLOUD) output -json hosts) && \
	  python3 infra/cloud-gitops.py $$(jq -r .launchpad <<<"$$hosts") $$(jq -r .services <<<"$$hosts")

cloud-start: ## Hand Launchpad to Argo CD on AWS. Needs the tunnel: `make cloud-connect` in Self-Heal
	sed '/launchpad-gitops\.git/{n;s/targetRevision: main/targetRevision: aws/}' infra/argocd/bootstrap.yaml | $(CLOUD_K) apply -f -

cloud-status: ## Apps and pods that are not running on AWS, and the website
	@$(CLOUD_K) -n argocd get applications -o custom-columns=APP:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status
	@echo; $(CLOUD_K) get pods -A --field-selector=status.phase!=Running,status.phase!=Succeeded
	@url=https://$$($(TF_CLOUD) output -json hosts | jq -r .launchpad); curl -sS -m 10 -o /dev/null -w "$$url: HTTP %{http_code}\n" $$url

cloud-down: cloud-init ## Delete the two addresses (asks first). Always before Self-Heal's own `make cloud-down`
	$(TF_CLOUD) destroy
