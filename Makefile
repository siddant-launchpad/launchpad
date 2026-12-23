SHELL := /bin/bash
# The cluster belongs to Self-Heal (~/Desktop/Self-Heal). Launchpad only adds to it and never deletes it.
NODE  := self-heal-control-plane
K     := kubectl --context kind-self-heal
URL   := http://launchpad.localhost

.PHONY: up status test stop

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

test: ## Offline checks
	terraform fmt -check -recursive infra
	terraform -chdir=infra/github init -backend=false -input=false >/dev/null
	terraform -chdir=infra/github validate

stop: ## Pause the whole cluster to free RAM. This pauses Self-Heal too. Data is kept; `make up` resumes
	docker stop $(NODE)
