ifeq ($(OS),Windows_NT)
PYTHON := .venv/Scripts/python.exe
RUFF := .venv/Scripts/ruff.exe
else
PYTHON := .venv/bin/python
RUFF := .venv/bin/ruff
endif

.PHONY: up test lint migrate shell
up: migrate
	$(PYTHON) manage.py runserver 127.0.0.1:8000

test:
	$(PYTHON) -m pytest -q

lint:
	$(RUFF) check .
	$(RUFF) format --check .

migrate:
	$(PYTHON) manage.py migrate

shell:
	$(PYTHON) manage.py shell
