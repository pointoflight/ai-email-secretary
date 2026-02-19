.PHONY: help build up down migrate seed logs test lint

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

build: ## Build Docker images
	docker compose build

up: ## Start all services
	docker compose up -d

down: ## Stop all services
	docker compose down

migrate: ## Run database migrations
	docker compose --profile migrate run --rm migrate

seed: ## Seed templates from YAML into database
	docker compose exec worker python scripts/seed_templates.py

logs: ## Tail worker logs
	docker compose logs -f worker

logs-all: ## Tail all service logs
	docker compose logs -f

test: ## Run tests locally
	PYTHONPATH=. pytest tests/ -v

test-docker: ## Run tests in Docker
	docker compose exec worker pytest tests/ -v

restart-worker: ## Restart the Celery worker
	docker compose restart worker

shell: ## Open a Python shell in the worker container
	docker compose exec worker python

status: ## Show container status
	docker compose ps

fresh: build migrate up seed ## Full fresh deployment
