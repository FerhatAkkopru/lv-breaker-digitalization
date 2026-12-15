# Shortcuts for running the system with Docker Compose.
# Every command reads secrets from .env inside the containers; nothing here prints them.
#
#   make help

COMPOSE      := docker compose
BACKUP_DIR   := data/backups
CHECK_DB     := lv_migration_check
# Target of db-downgrade: "-1" = one step back, or a revision id such as dec07f2c2f92.
TO           ?= -1
# Number of reading workers for `make workers`.
N            ?= 2

.DEFAULT_GOAL := help
.PHONY: help up up-release down logs workers dev-api dev-worker dev-ui check db-status db-history db-upgrade db-downgrade db-backup db-restore db-check-migrations audit

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-20s %s\n", $$1, $$2}'

up: ## Build and start everything; the screens are then on http://localhost:8080
	$(COMPOSE) up -d --build

up-release: ## Start everything from the published images, no build (LV_VERSION=v0.13.1; latest by default)
	$(COMPOSE) -f docker-compose.yml -f docker-compose.release.yml up -d --no-build

down: ## Stop everything (data volumes are kept)
	$(COMPOSE) down

logs: ## Follow the API and worker logs
	$(COMPOSE) logs -f backend worker

workers: ## Run N reading workers in Docker: make workers N=3 (each needs ~0.5 GB)
	$(COMPOSE) up -d --scale worker=$(N) worker

# --- development on this machine: native speed, no emulation. One terminal each. ----

dev-api: ## Run the API here with reload; the database stays in Docker
	$(COMPOSE) up -d db
	$(COMPOSE) stop backend worker
	cd backend && uv run --env-file ../.env alembic upgrade head
	cd backend && uv run --env-file ../.env uvicorn app.main:create --factory --reload

dev-worker: ## Run the reading worker here (native OCR)
	cd backend && uv run --env-file ../.env python -m app.worker

dev-ui: ## Run the screens on http://localhost:5173
	cd frontend && npm run dev

check: ## What CI checks on every pull request: backend tests (TEST_DATABASE_URL from .env), frontend lint and build
	cd backend && uv run --env-file ../.env pytest -q
	cd frontend && npm run lint && npm run build

db-status: ## Show the revision the database is at
	$(COMPOSE) run --rm migrate alembic current

db-history: ## List all migrations, newest first
	$(COMPOSE) run --rm migrate alembic history --verbose

db-upgrade: ## Apply all pending migrations
	$(COMPOSE) run --rm migrate alembic upgrade head

db-downgrade: ## Undo migrations (TO=-1 by default); backs up and stops the API and worker first
	@printf 'This undoes migrations down to "%s" and may drop columns with their data.\nType yes to continue: ' '$(TO)'; \
	 read answer; [ "$$answer" = "yes" ] || { echo "Cancelled."; exit 1; }
	$(MAKE) --no-print-directory db-backup
	$(COMPOSE) stop backend worker
	$(COMPOSE) run --rm migrate alembic downgrade $(TO)
	$(COMPOSE) run --rm migrate alembic current
	@echo "API and worker are stopped. Start an image that matches this schema, or run: make db-upgrade && $(COMPOSE) start backend worker"

db-backup: ## Dump the database to data/backups (git-ignored)
	@mkdir -p $(BACKUP_DIR)
	@file="$(BACKUP_DIR)/lvapp-$$(date +%Y%m%d-%H%M%S).dump"; \
	 $(COMPOSE) exec -T db sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --format=custom' > "$$file" \
	 && echo "Backup written to $$file" || { rm -f "$$file"; echo "Backup failed."; exit 1; }

db-restore: ## Restore a backup: make db-restore FILE=data/backups/....dump
	@[ -n "$(FILE)" ] && [ -f "$(FILE)" ] || { echo "Usage: make db-restore FILE=data/backups/<name>.dump"; exit 1; }
	@printf 'This replaces the current database with %s.\nType yes to continue: ' '$(FILE)'; \
	 read answer; [ "$$answer" = "yes" ] || { echo "Cancelled."; exit 1; }
	$(COMPOSE) stop backend worker
	$(COMPOSE) exec -T db sh -c 'pg_restore -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --clean --if-exists --no-owner' < "$(FILE)"
	$(COMPOSE) start backend worker

db-check-migrations: ## Prove every migration can be undone: up, down to base, up again, in a throwaway database
	$(COMPOSE) build migrate
	$(COMPOSE) exec -T db sh -c 'dropdb -U "$$POSTGRES_USER" --if-exists $(CHECK_DB) && createdb -U "$$POSTGRES_USER" $(CHECK_DB)'
	$(COMPOSE) run --rm migrate sh -c 'export DATABASE_URL="$${DATABASE_URL%/*}/$(CHECK_DB)" \
	  && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic check'; \
	 status=$$?; \
	 $(COMPOSE) exec -T db sh -c 'dropdb -U "$$POSTGRES_USER" --if-exists $(CHECK_DB)'; \
	 [ $$status -eq 0 ] && echo "Migrations go up and down cleanly." || { echo "Migration check FAILED."; exit $$status; }

audit: ## Look for known vulnerabilities in the backend and frontend dependencies
	cd backend && req=$$(mktemp) && uv export --frozen --no-dev --no-hashes --no-emit-project -o $$req >/dev/null \
	  && uvx pip-audit --disable-pip --no-deps -r $$req; status=$$?; rm -f $$req; exit $$status
	cd frontend && npm audit --omit=dev
