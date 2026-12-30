# One command runs every check. Each recipe line stops `make` when it fails.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

SERVICE = uv run --locked --directory service
WEB = npm --prefix web run
# Reading or writing text with the platform's default encoding fails the test that does it (PEP 597).
# Schemathesis reads its own settings schema that way as pytest loads it: the one exception.
# -n auto spreads the tests over one process per core (pytest-xdist); each test has its own store.
PYTEST = PYTHONWARNDEFAULTENCODING=1 $(SERVICE) pytest -n auto -W error::EncodingWarning \
  -W ignore::EncodingWarning:schemathesis.config._validator
WEB_DEPS = web/node_modules/.package-lock.json
SCRIPTS = uv run --quiet --locked --project service python scripts

# The web's API types are generated from the service's OpenAPI document. The store path is
# never opened: the document needs no running service.
OPENAPI = $(SERVICE) python -c 'import json, pathlib; from aiberfinance.api import create_app; print(json.dumps(create_app(pathlib.Path("unused.db"), capture_token="unused").openapi()))'
API_TYPES = web/src/api/schema.ts
GENERATE_API_TYPES = $(OPENAPI) | web/node_modules/.bin/openapi-typescript

.PHONY: check service-check web-check contract-check e2e api-types dev fix hunt schema-hash merge-main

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
# The suite's ports are fixed, so it runs under a lock in the git folder every worktree shares:
# the suites of two worktrees take turns.
# CI gives each of its machines a share of the suite: `make e2e E2E_SHARD=1/4`. Set to nothing here,
# so one left in the shell's environment never shrinks a local run.
E2E_SHARD =
e2e: $(WEB_DEPS)
	cd web && npx playwright install chromium
	$(SCRIPTS)/run_locked.py "$$(git rev-parse --git-common-dir)/e2e.lock" $(WEB) e2e $(if $(E2E_SHARD),-- --shard=$(E2E_SHARD))

# Takes the README's screenshots again, into docs/assets/. Run it after a change they would show.
.PHONY: readme-shots
readme-shots: $(WEB_DEPS)
	cd web && npx playwright install chromium
	$(SCRIPTS)/run_locked.py "$$(git rev-parse --git-common-dir)/e2e.lock" $(WEB) readme-shots

# The undo property test with 2,000 sequences instead of the few every run tries: 3 to 5
# minutes. Run it after changing what a change records or undoes. It is one test, so -n 0: more
# processes would only add their start.
hunt:
	HYPOTHESIS_PROFILE=hunt $(PYTEST) -n 0 tests/test_undoing_any_sequence_of_changes.py

# The git hooks live in .githooks/; `make hooks` points git at them, and `make check` runs it,
# so no clone that has been checked commits without them. The path
# is relative, so each worktree runs the hooks of its own checkout. hooks-check holds the
# hooks' scripts in scripts/ to the service's standards, with its tools and settings, and the
# containers' tests in deploy/ too, which only `make containers-check` runs.
.PHONY: hooks hooks-check
hooks:
	git config core.hooksPath .githooks
	git config rerere.enabled true  # a conflict resolved once is resolved again by itself

hooks-check:
	$(SERVICE) ruff check ../scripts ../deploy
	$(SERVICE) ruff format --check ../scripts ../deploy
	$(SERVICE) mypy ../scripts ../deploy
	$(PYTEST) ../scripts

# Measures what the owner waits for against its budgets, on the demo store and the built web, and
# fails when something is over. Not part of `check`: run it when a change could slow the app
# down. CI runs it in a job of its own.
.PHONY: bench
bench: $(WEB_DEPS)
	$(WEB) build
	$(SERVICE) python demo/benchmark.py

# Not part of `check` nor of CI: it needs the private samples in .scratch/. Run it after
# changing the notice reader or the text trimming; it prints counts, never a sample's text.
.PHONY: private-check
private-check:
	uv run --locked --project service python scripts/private_check.py

# Repairs what the checks only report and a tool can mend: formatting and the linters' safe
# fixes. ruff exits zero here so the web is fixed too; `make check` reports what is left.
# Then it runs what the pre-commit hook would refuse over the working tree, so an oversized
# file or a value from a private sample shows now and not at the commit.
fix: $(WEB_DEPS)
	$(SERVICE) ruff check --fix --exit-zero . ../scripts ../deploy
	$(SERVICE) ruff format . ../scripts ../deploy
	$(WEB) fix
	$(SCRIPTS)/check_file_size.py --worktree
	$(SCRIPTS)/check_private_values.py --worktree

# Service and web together on the demo store (demo.db, git-ignored), generated anew on every
# start so its purchases always end yesterday; Ctrl+C stops both. No backups, even with a key in
# .env: the demo's would push the real ones out of their folder.
# kill 0 ends the whole process group, so no --reload child survives the exit. It signals this
# shell too, so the traps are cleared first: bash 5 crashes when they re-enter themselves.
dev: $(WEB_DEPS)
	rm -f demo.db
	$(SERVICE) python demo/generate.py $(CURDIR)/demo.db
	trap 'trap - INT TERM EXIT; kill 0' INT TERM EXIT; \
	AIBERFINANCE_STORE=$(CURDIR)/demo.db AIBERFINANCE_CAPTURE_TOKEN=dev-token AIBERFINANCE_BACKUP_PUBLIC_KEY= \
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
# A port answers unless curl is refused there (exit 7). The servers are found by their command
# lines, which these ports make unique: uv and npm only wrap them, so their process ids would miss
# them, and a server not listening yet is found too. The [s] and [p] keep the pattern from
# matching the shell that runs pkill.
VERIFY_ANSWERS = (curl -s -o /dev/null --max-time 2 http://127.0.0.1:$(1) || [ $$? -ne 7 ])
VERIFY_SERVERS = "[s]erve:app --reload --port $(VERIFY_SERVICE_PORT)" "[p]ort $(VERIFY_WEB_PORT) --strictPort"

.PHONY: verify-up verify-look verify-down
# The servers' output goes to files, so nothing holds this command's output open once it ends.
# A start that does not answer, or logs an error, prints the logs' tail and stops what it started. Vite allows one dev
# server per project and mode, so a mode of its own lets it run beside `make dev`.
verify-up: $(WEB_DEPS)
	for port in $(VERIFY_SERVICE_PORT) $(VERIFY_WEB_PORT); do if $(call VERIFY_ANSWERS,$$port); then \
	  echo "Port $$port is taken: make verify-down, or set VERIFY_SERVICE_PORT and VERIFY_WEB_PORT." >&2; exit 1; fi; done
	if [ -e $(VERIFY_DIR) ]; then \
	  echo ".verify/ is there: an app from this checkout may still run. make verify-down first." >&2; exit 1; fi
	mkdir $(VERIFY_DIR)
	$(SERVICE) python demo/generate.py $(VERIFY_DIR)/store.db
	AIBERFINANCE_STORE=$(VERIFY_DIR)/store.db AIBERFINANCE_CAPTURE_TOKEN=dev-token AIBERFINANCE_BACKUP_PUBLIC_KEY= \
	  $(SERVICE) $(if $(wildcard .env),--env-file $(CURDIR)/.env) \
	  uvicorn --factory --app-dir demo serve:app --reload --port $(VERIFY_SERVICE_PORT) \
	  >$(VERIFY_DIR)/service.log 2>&1 </dev/null &
	AIBERFINANCE_API=http://127.0.0.1:$(VERIFY_SERVICE_PORT) \
	  $(WEB) dev -- --mode verify --host 127.0.0.1 --port $(VERIFY_WEB_PORT) --strictPort \
	  >$(VERIFY_DIR)/web.log 2>&1 </dev/null &
	for url in http://127.0.0.1:$(VERIFY_SERVICE_PORT)/api/inbox http://127.0.0.1:$(VERIFY_WEB_PORT); do \
	  for _ in $$(seq 80); do \
	    curl -sf --max-time 2 -o /dev/null $$url && continue 2; \
	    grep -qE "Traceback|ERROR:|Error:" $(VERIFY_DIR)/*.log && break; sleep 0.5; done; \
	  tail -n 40 $(VERIFY_DIR)/*.log >&2; $(MAKE) --no-print-directory verify-down >/dev/null; exit 1; done
	echo "Web: http://127.0.0.1:$(VERIFY_WEB_PORT)  API: http://127.0.0.1:$(VERIFY_SERVICE_PORT)/docs  Logs: .verify/"

# One look at the running app: every screen at three sizes and the flows an agent wrote in
# web/verify/scratch/, then the warnings and errors the logs gained since the last look, so an
# error already fixed fails no later look. A new traceback fails it too.
verify-look: $(WEB_DEPS)
	curl -sf -o /dev/null http://127.0.0.1:$(VERIFY_WEB_PORT) \
	  || { echo "Nothing answers on port $(VERIFY_WEB_PORT): make verify-up first." >&2; exit 1; }
	status=0; \
	(cd web && VERIFY_WEB_PORT=$(VERIFY_WEB_PORT) npx playwright test -c verify/playwright.config.ts) || status=1; \
	echo "Warnings and errors in .verify/ since the last look:"; \
	for log in $(VERIFY_DIR)/service.log $(VERIFY_DIR)/web.log; do \
	  seen=$$(cat $$log.seen 2>/dev/null || echo 0); \
	  new=$$(tail -c +$$((seen + 1)) $$log); \
	  printf '%s\n' "$$new" | grep -E "WARNING|ERROR|Traceback|Error:" | sed "s|^|  $$(basename $$log): |" || true; \
	  case "$$new" in *Traceback*) echo "The service raised: see its traceback." >&2; status=1;; esac; \
	  wc -c < $$log > $$log.seen; done; \
	exit $$status

# Keeps .verify/ while either port still answers, so a stop that failed never takes the logs.
verify-down:
	for server in $(VERIFY_SERVERS); do pkill -f "$$server" || true; done
	for _ in $$(seq 50); do \
	  $(call VERIFY_ANSWERS,$(VERIFY_SERVICE_PORT)) || $(call VERIFY_ANSWERS,$(VERIFY_WEB_PORT)) || break; sleep 0.2; done
	if $(call VERIFY_ANSWERS,$(VERIFY_SERVICE_PORT)) || $(call VERIFY_ANSWERS,$(VERIFY_WEB_PORT)); then \
	  echo "Port $(VERIFY_SERVICE_PORT) or $(VERIFY_WEB_PORT) still answers: stop it by hand; .verify/ is kept." >&2; exit 1; fi
	rm -rf $(VERIFY_DIR)

# The app in containers (deploy/), the way a server runs it: it builds both images and waits
# until they answer. containers-up takes its settings from .env, and containers-down leaves its
# store in its volume. containers-demo runs beside it on a made-up store, with nothing from
# .env; containers-demo-down takes that store away.
# -p, because a COMPOSE_PROJECT_NAME in the shell wins over the files' own name: the demo would
# then run on the real store, and delete it.
CONTAINERS = docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml
CONTAINERS_DEMO = docker compose -p aiberfinance-demo --env-file /dev/null -f deploy/compose.yaml -f deploy/compose.demo.yaml
# The commit the images are built from, with -dirty when the checkout holds anything else.
BUILT_FROM = AIBERFINANCE_COMMIT="$$(git rev-parse HEAD)$$([ -z "$$(git status --porcelain)" ] || echo -dirty)"

.PHONY: containers-up containers-down containers-demo containers-demo-down containers-check
containers-up:
	$(BUILT_FROM) $(CONTAINERS) up --build --detach --wait
	echo "Web: http://$$($(CONTAINERS) port web 8080)"

containers-down:
	$(CONTAINERS) down

containers-demo:
	$(BUILT_FROM) $(CONTAINERS_DEMO) up --build --detach --wait
	echo "Web: http://$$($(CONTAINERS_DEMO) port web 8080)"

containers-demo-down:
	$(CONTAINERS_DEMO) down --volumes

# Not part of `check`: it needs Docker and builds the images. CI runs it in a job of its own.
containers-check:
	$(PYTEST) -n 0 ../deploy

# After bumping SCHEMA_VERSION: records the hash of schema.sql and built_in.sql in store/base.py.
schema-hash:
	$(SCRIPTS)/record_schema_hash.py

# Merges origin/main into this branch and mends the generated conflicts (API types, schema
# hash); any other conflict it lists and leaves to you. Commits, never pushes.
merge-main:
	$(SCRIPTS)/merge_main.py

# Through a temp file, so a failed generation never leaves schema.ts empty.
api-types: $(WEB_DEPS)
	$(GENERATE_API_TYPES) > $(API_TYPES).tmp
	mv $(API_TYPES).tmp $(API_TYPES)

# npm, unlike uv, does not install on demand: reinstall whenever the lockfile changes.
$(WEB_DEPS): web/package-lock.json
	npm --prefix web ci
