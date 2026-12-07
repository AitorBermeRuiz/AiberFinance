# One command runs every check. Each recipe line stops `make` when it fails.

SERVICE = uv run --locked --directory service

.PHONY: check service-check

check: service-check

service-check:
	$(SERVICE) ruff check
	$(SERVICE) ruff format --check
	$(SERVICE) mypy
	$(SERVICE) pytest
