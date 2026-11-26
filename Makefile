.PHONY: run test migrate makemigrations shell lint clean build up down logs

# --- Development commands (inside Docker) ---

build:
	docker compose build

up:
	docker compose up

down:
	docker compose down

logs:
	docker compose logs -f web

# --- Run inside the web container ---

run:
	docker compose exec web python manage.py runserver 0.0.0.0:8000

migrate:
	docker compose exec web python manage.py migrate

makemigrations:
	docker compose exec web python manage.py makemigrations

shell:
	docker compose exec web python manage.py shell

createsuperuser:
	docker compose exec web python manage.py createsuperuser

test:
	docker compose exec web pytest -v

test-cov:
	docker compose exec web pytest --cov=apps --cov-report=term-missing -v

seed:
	docker compose exec web python manage.py seed_demo_data

check:
	docker compose exec web python manage.py check

check-deploy:
	docker compose exec web python manage.py check --deploy

# --- Local (without Docker) ---

local-run:
	python manage.py runserver

local-test:
	pytest -v

local-migrate:
	python manage.py migrate

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
