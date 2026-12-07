.PHONY: help install init train simulate serve test lint report docker-up docker-down clean

PY ?= python
VENV ?= .venv
BIN := $(VENV)/bin
ifeq ($(OS),Windows_NT)
	BIN := $(VENV)/Scripts
	PY := $(BIN)/python.exe
else
	PY := $(BIN)/python
endif

help:
	@echo "install   — создать окружение и поставить зависимости"
	@echo "init      — создать схему БД и справочники"
	@echo "train     — обучить модель на синтетической выборке"
	@echo "simulate  — прогнать симулятор робота"
	@echo "serve     — запустить API и дашборд (http://localhost:8000)"
	@echo "test      — прогнать тесты"
	@echo "report    — сформировать отчёт за сутки"

install:
	$(PY) -m venv $(VENV)
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/pip install -r requirements-dev.txt

init:
	$(BIN)/python scripts/init_db.py
	$(BIN)/python scripts/seed_demo.py

train:
	$(BIN)/python scripts/train_model.py --per-state 220 --trees 60

simulate:
	$(BIN)/python scripts/run_simulator.py --seconds 90

serve:
	$(BIN)/python -m uvicorn predictbot.api.app:app --host 0.0.0.0 --port 8000

test:
	$(BIN)/python -m pytest -q

report:
	$(BIN)/python -m predictbot.cli report --hours 24

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

clean:
	rm -rf data reports models .pytest_cache
