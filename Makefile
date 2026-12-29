.PHONY: setup dev run check test lint tokens train backup lock clean-db

PY := backend/.venv/bin
PORT ?= 8000

# macOS can mark .venv as hidden, and Python ignores hidden .pth files, which is how an editable install is found.
# Naming the source folder here works either way.
export PYTHONPATH := $(CURDIR)/backend/src

setup: ## Install everything, build the client, create a database with demo payments
	python3 -m venv backend/.venv
	$(PY)/pip install --quiet -c backend/constraints.txt -e 'backend[dev,postgres]'
	cd frontend && npm ci && npm run build
	$(PY)/countersign setup --demo

run: ## Serve the built app on http://localhost:8000, or another port with PORT=8001
	@echo "Countersign: http://localhost:$(PORT)  (Ctrl+C stops it)"
	@$(PY)/countersign serve --port $(PORT)

dev: ## API with reload on :8000, client with hot reload on http://localhost:5173
	@trap 'kill 0' INT TERM EXIT; \
	$(PY)/countersign serve --reload & \
	(cd frontend && npm run dev) & \
	wait

check: lint test ## Everything CI runs

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy
	cd frontend && npm run typecheck && npm run lint && npm run design:lint && npm run tokens:check

test:
	cd backend && .venv/bin/pytest -n auto
	cd frontend && npm test

tokens: ## Regenerate CSS variables from DESIGN.md
	cd frontend && npm run tokens

train: ## Retrain and re-evaluate the model (about 40 seconds)
	$(PY)/countersign train

backup: ## Copy the database into var/backups and check the copy. Safe while the app runs
	$(PY)/countersign backup

lock: ## Record the installed versions as the tested ones
	( echo "# Exact versions that were tested together. Refresh with: make lock"; \
	  $(PY)/pip freeze --exclude-editable ) > backend/constraints.txt

clean-db: ## Delete the local database and start again with demo payments
	rm -f var/countersign.db var/countersign.db-wal var/countersign.db-shm
	$(PY)/countersign setup --demo
