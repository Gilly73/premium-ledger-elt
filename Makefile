SHELL := /bin/sh
DC := docker compose

.PHONY: up down ps logs rebuild

up:
	$(DC) up -d --build

down:
	$(DC) down -v

ps:
	$(DC) ps

logs:
	$(DC) logs -f api worker

rebuild:
	$(DC) build --no-cache

bronze-sample:
	$(DC) exec api python -m premium_ledger.elt.bronze_generate --ingest-date 2024-01-31 --from 2024-01-01 --to 2024-01-31 --seed 42 --policies 6

