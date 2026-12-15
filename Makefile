# One command runs every check. Each recipe line stops `make` when it fails.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

SERVICE = uv run --locked --directory service
WEB = npm --prefix web run
# Reading or writing text with the platform's default encoding fails the test that does it (PEP 597).
# Schemathesis reads its own settings schema that way as pytest loads it: the one exception.
PYTEST = PYTHONWARNDEFAULTENCODING=1 $(SERVICE) pytest -W error::EncodingWarning \
  -W ignore::EncodingWarning:schemathesis.config._validator
WEB_DEPS = web/node_modules/.package-lock.json

# The web's API types are generated from the service's OpenAPI document. The store path is
# never opened: the document needs no running service.
OPENAPI = $(SERVICE) python -c 'import json, pathlib; from aiberfinance.api import create_app; print(json.dumps(create_app(pathlib.Path("unused.db"), capture_token="unused").openapi()))'
API_TYPES = web/src/api/schema.ts
GENERATE_API_TYPES = $(OPENAPI) | web/node_modules/.bin/openapi-typescript

.PHONY: check service-check web-check contract-check e2e api-types dev fix

check: hooks hooks-check service-check web-check contract-check e2e

service-check:
	$(SERVICE) ruff check
	$(SERVICE) ruff format --check
	$(SERVICE) mypy
	$(PYTEST)

web-check: $(WEB_DEPS)
	$(WEB) lint
	$(WEB) typecheck
	$(WEB) test

# Fails when the committed API types no longer match the service: run `make api-types`.
contract-check: $(WEB_DEPS)
	$(GENERATE_API_TYPES) | diff -u $(API_TYPES) -

# The browser lives outside node_modules, so it is checked on every run; installed, it is a no-op.
e2e: $(WEB_DEPS)
	cd web && npx playwright install chromium
	$(WEB) e2e

# The git hooks live in .githooks/; `make hooks` points git at them, and `make check` runs it,
# so no clone that has been checked commits without them. The path
# is relative, so each worktree runs the hooks of its own checkout. hooks-check holds the
# hooks' scripts in scripts/ to the service's standards, with its tools and settings.
.PHONY: hooks hooks-check
hooks:
	git config core.hooksPath .githooks

hooks-check:
	$(SERVICE) ruff check ../scripts
	$(SERVICE) ruff format --check ../scripts
	$(SERVICE) mypy ../scripts
	$(PYTEST) ../scripts

# Not part of `check` nor of CI: it needs the private samples in .scratch/. Run it after
# changing the notice reader or the text trimming; it prints counts, never a sample's text.
.PHONY: private-check
private-check:
	uv run --locked --project service python scripts/private_check.py

# Repairs what the checks only report and a tool can mend: formatting and the linters' safe
# fixes. ruff exits zero here so the web is fixed too; `make check` reports what is left.
fix: $(WEB_DEPS)
	$(SERVICE) ruff check --fix --exit-zero . ../scripts
	$(SERVICE) ruff format . ../scripts
	$(WEB) fix

# Service and web together on the demo store (demo.db, git-ignored), generated anew on every
# start so its purchases always end yesterday; Ctrl+C stops both.
# kill 0 ends the whole process group, so no --reload child survives the exit. It signals this
# shell too, so the traps are cleared first: bash 5 crashes when they re-enter themselves.
dev: $(WEB_DEPS)
	rm -f demo.db
	$(SERVICE) python demo/generate.py $(CURDIR)/demo.db
	trap 'trap - INT TERM EXIT; kill 0' INT TERM EXIT; \
	AIBERFINANCE_STORE=$(CURDIR)/demo.db AIBERFINANCE_CAPTURE_TOKEN=dev-token \
	  $(SERVICE) $(if $(wildcard .env),--env-file $(CURDIR)/.env) \
	  uvicorn --factory --app-dir demo serve:app --reload & \
	$(WEB) dev & \
	wait

# The app in the background, for an agent to drive and look at while `make dev` and the
# end-to-end run keep theirs: ports of its own and a store and logs in .verify/, fresh on every
# start. The same AI as dev: the real one when .env configures it. `make verify-down` stops it.
VERIFY_SERVICE_PORT ?= 8020
VERIFY_WEB_PORT ?= 5190
VERIFY_DIR = $(CURDIR)/.verify
VERIFY_PORTS = tcp:$(VERIFY_SERVICE_PORT),$(VERIFY_WEB_PORT)

.PHONY: verify-up verify-down
# The servers' output goes to files, so nothing holds this command's output open once it ends.
verify-up: $(WEB_DEPS)
	if lsof -ti $(VERIFY_PORTS) -sTCP:LISTEN >/dev/null; then \
	  echo "Port $(VERIFY_SERVICE_PORT) or $(VERIFY_WEB_PORT) is taken: make verify-down, or set VERIFY_SERVICE_PORT and VERIFY_WEB_PORT." >&2; exit 1; fi
	rm -rf $(VERIFY_DIR)
	mkdir $(VERIFY_DIR)
	$(SERVICE) python demo/generate.py $(VERIFY_DIR)/store.db
	AIBERFINANCE_STORE=$(VERIFY_DIR)/store.db AIBERFINANCE_CAPTURE_TOKEN=dev-token \
	  $(SERVICE) $(if $(wildcard .env),--env-file $(CURDIR)/.env) \
	  uvicorn --factory --app-dir demo serve:app --reload --port $(VERIFY_SERVICE_PORT) \
	  >$(VERIFY_DIR)/service.log 2>&1 </dev/null &
	AIBERFINANCE_API=http://127.0.0.1:$(VERIFY_SERVICE_PORT) \
	  $(WEB) dev -- --host 127.0.0.1 --port $(VERIFY_WEB_PORT) --strictPort \
	  >$(VERIFY_DIR)/web.log 2>&1 </dev/null &
	for url in http://127.0.0.1:$(VERIFY_SERVICE_PORT)/api/inbox http://127.0.0.1:$(VERIFY_WEB_PORT); do \
	  curl -sf --retry 60 --retry-connrefused --retry-delay 1 -o /dev/null $$url \
	    || { tail -n 20 $(VERIFY_DIR)/*.log >&2; exit 1; }; done
	echo "Web: http://127.0.0.1:$(VERIFY_WEB_PORT)  API: http://127.0.0.1:$(VERIFY_SERVICE_PORT)/docs  Logs: .verify/"

# Stops whatever listens on the verify ports: uv and npm only wrap the servers, so their own
# process ids would leave the servers running.
verify-down:
	pids=$$(lsof -ti $(VERIFY_PORTS) -sTCP:LISTEN || true); \
	if [ -n "$$pids" ]; then kill $$pids; fi; \
	for _ in $$(seq 50); do lsof -ti $(VERIFY_PORTS) -sTCP:LISTEN >/dev/null || break; sleep 0.2; done
	rm -rf $(VERIFY_DIR)

# Through a temp file, so a failed generation never leaves schema.ts empty.
api-types: $(WEB_DEPS)
	$(GENERATE_API_TYPES) > $(API_TYPES).tmp
	mv $(API_TYPES).tmp $(API_TYPES)

# npm, unlike uv, does not install on demand: reinstall whenever the lockfile changes.
$(WEB_DEPS): web/package-lock.json
	npm --prefix web ci
