ifeq ($(OS),Windows_NT)
PYTHON_BOOTSTRAP ?= py -3.12
PYTHON := .venv/Scripts/python.exe
else
PYTHON_BOOTSTRAP ?= python3
PYTHON := .venv/bin/python
endif

PYTHON_SOURCES := apps config tests manage.py
.DEFAULT_GOAL := up

.PHONY: setup deps up test lint format-check format check migrate shell demo reconcile schema

setup: deps
	$(PYTHON) -m config.local_env

deps: $(PYTHON)
	$(PYTHON) -m pip install -r requirements-dev.txt

$(PYTHON):
	$(PYTHON_BOOTSTRAP) -m venv .venv

up: migrate
	$(PYTHON) manage.py runserver 127.0.0.1:8000

test:
	$(PYTHON) -m pytest -q

lint: format-check
	$(PYTHON) -m ruff check .

format-check:
	$(PYTHON) -m black --check --diff $(PYTHON_SOURCES)

format:
	$(PYTHON) -m black $(PYTHON_SOURCES)

check:
	$(PYTHON) manage.py check
	$(PYTHON) manage.py makemigrations --check --dry-run

migrate:
	$(PYTHON) manage.py migrate

shell:
	$(PYTHON) manage.py shell

demo: migrate
	$(PYTHON) manage.py seed_demo

reconcile:
	$(PYTHON) manage.py recalc_economy

schema:
	$(PYTHON) manage.py spectacular --validate --file .local-schema.yml
