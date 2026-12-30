export COMPOSE_DISABLE_ENV_FILE := 1

ifeq ($(OS),Windows_NT)
	PLATFORM := windows
	PS ?= powershell
	SHELL := cmd.exe
	PYTHON_BIN ?= python
	CONFIG_SCRIPT := $(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/config.ps1
else
	PLATFORM := unix
	SHELL := /bin/sh
	PYTHON_BIN ?= python3
	CONFIG_SCRIPT := bash scripts/config.sh
endif

COMPOSE := $(PYTHON_BIN) scripts/compose.py

.DEFAULT_GOAL := help

.PHONY: help config config-ui install install-win install-mac start stop restart check check-win check-mac ps logs test docker-build reset

help:
	@echo "my-mall commands"
	@echo "  make install      Install local development dependencies (Windows/macOS auto-detect)"
	@echo "  make config       Create config/config.yaml from the example if missing"
	@echo "  make config-ui    Open the graphical configuration program"
	@echo "  make start        Build images and start all services with Docker Compose"
	@echo "  make stop         Stop and remove containers (MySQL data volume is kept)"
	@echo "  make restart      Restart the deployment"
	@echo "  make check        Wait for and verify web, agent-service, mall-service and MySQL"
	@echo "  make ps           Show container status"
	@echo "  make logs         Follow service logs"
	@echo "  make test         Run local tests and the web production build"
	@echo "  make reset        Remove containers AND the local MySQL data volume"

config:
	@$(CONFIG_SCRIPT)

config-ui: config
	$(PYTHON_BIN) configure.py

install:
ifeq ($(PLATFORM),windows)
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/install.ps1
else
	bash scripts/install.sh
endif

install-win:
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/install.ps1

install-mac:
	bash scripts/install.sh

start: config
	$(COMPOSE) up -d --build --wait

stop:
	$(COMPOSE) down

restart: stop start

check:
ifeq ($(PLATFORM),windows)
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1
else
	bash scripts/check.sh
endif

check-win:
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1

check-mac:
	bash scripts/check.sh

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f --tail=200

test:
ifeq ($(PLATFORM),windows)
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1
else
	bash scripts/test.sh
endif

docker-build:
	$(COMPOSE) build

reset:
	$(COMPOSE) down -v --remove-orphans

