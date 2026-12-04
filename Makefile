.PHONY: venv lint type test up down clean store-migrate

VENV_PYTHON := .venv/bin/python

venv:
	python3.12 -m venv .venv
	$(VENV_PYTHON) -m pip install -r requirements-dev.txt
	$(VENV_PYTHON) -m pip install --no-build-isolation -e libs/ideacommon

lint:
	$(VENV_PYTHON) -m ruff check .

type:
	@set --; for directory in libs services; do \
		if [ -n "$$(find "$$directory" -type f \( -name '*.py' -o -name '*.pyi' \) -print -quit)" ]; then \
			set -- "$$@" "$$directory"; \
		fi; \
	done; \
	if [ "$$#" -gt 0 ]; then \
		$(VENV_PYTHON) -m mypy "$$@"; \
	else \
		printf '%s\n' 'No Python files to type-check.'; \
	fi

test:
	@status=0; $(VENV_PYTHON) -m pytest || status=$$?; \
	if [ "$$status" -eq 5 ]; then exit 0; fi; \
	exit "$$status"

up:
	docker compose up -d

down:
	docker compose down

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache
	find libs services jobs -type d -name __pycache__ -prune -exec rm -rf {} +

store-migrate:
	$(VENV_PYTHON) -m alembic -c services/store/alembic.ini upgrade head
