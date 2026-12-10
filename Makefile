# Shortcuts for running the system with Docker Compose.
# Every command reads secrets from .env inside the containers; nothing here prints them.
#
#   make help

COMPOSE      := docker compose
BACKUP_DIR   := data/backups
CHECK_DB     := lv_migration_check
# Target of db-downgrade: "-1" = one step back, or a revision id such as dec07f2c2f92.
TO           ?= -1

.DEFAULT_GOAL := help
.PHONY: help up down logs db-status db-history db-upgrade db-downgrade db-backup db-restore db-check-migrations

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-20s %s\n", $$1, $$2}'

up: ## Build and start db, migrate and backend
	$(COMPOSE) up -d --build

down: ## Stop everything (data volumes are kept)
	$(COMPOSE) down

logs: ## Follow the backend log
	$(COMPOSE) logs -f backend

db-status: ## Show the revision the database is at
	$(COMPOSE) run --rm migrate alembic current

db-history: ## List all migrations, newest first
	$(COMPOSE) run --rm migrate alembic history --verbose

db-upgrade: ## Apply all pending migrations
	$(COMPOSE) run --rm migrate alembic upgrade head

db-downgrade: ## Undo migrations (TO=-1 by default); backs up and stops the backend first
	@printf 'This undoes migrations down to "%s" and may drop columns with their data.\nType yes to continue: ' '$(TO)'; \
	 read answer; [ "$$answer" = "yes" ] || { echo "Cancelled."; exit 1; }
	$(MAKE) --no-print-directory db-backup
	$(COMPOSE) stop backend
	$(COMPOSE) run --rm migrate alembic downgrade $(TO)
	$(COMPOSE) run --rm migrate alembic current
	@echo "Backend is stopped. Start an image that matches this schema, or run: make db-upgrade && $(COMPOSE) start backend"

db-backup: ## Dump the database to data/backups (git-ignored)
	@mkdir -p $(BACKUP_DIR)
	@file="$(BACKUP_DIR)/lvapp-$$(date +%Y%m%d-%H%M%S).dump"; \
	 $(COMPOSE) exec -T db sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --format=custom' > "$$file" \
	 && echo "Backup written to $$file" || { rm -f "$$file"; echo "Backup failed."; exit 1; }

db-restore: ## Restore a backup: make db-restore FILE=data/backups/....dump
	@[ -n "$(FILE)" ] && [ -f "$(FILE)" ] || { echo "Usage: make db-restore FILE=data/backups/<name>.dump"; exit 1; }
	@printf 'This replaces the current database with %s.\nType yes to continue: ' '$(FILE)'; \
	 read answer; [ "$$answer" = "yes" ] || { echo "Cancelled."; exit 1; }
	$(COMPOSE) stop backend
	$(COMPOSE) exec -T db sh -c 'pg_restore -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --clean --if-exists --no-owner' < "$(FILE)"
	$(COMPOSE) start backend

db-check-migrations: ## Prove every migration can be undone: up, down to base, up again, in a throwaway database
	$(COMPOSE) exec -T db sh -c 'dropdb -U "$$POSTGRES_USER" --if-exists $(CHECK_DB) && createdb -U "$$POSTGRES_USER" $(CHECK_DB)'
	$(COMPOSE) run --rm migrate sh -c 'export DATABASE_URL="$${DATABASE_URL%/*}/$(CHECK_DB)" \
	  && alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic check'; \
	 status=$$?; \
	 $(COMPOSE) exec -T db sh -c 'dropdb -U "$$POSTGRES_USER" --if-exists $(CHECK_DB)'; \
	 [ $$status -eq 0 ] && echo "Migrations go up and down cleanly." || { echo "Migration check FAILED."; exit $$status; }
