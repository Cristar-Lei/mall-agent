COMPOSE ?= docker compose
ENV_FILE ?= .env

ifeq ($(OS),Windows_NT)
	PLATFORM := windows
	PS ?= powershell
	SHELL := cmd.exe
	ENV_SCRIPT := $(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/env.ps1
else
	PLATFORM := unix
	SHELL := /bin/sh
	ENV_SCRIPT := bash scripts/env.sh
endif

.DEFAULT_GOAL := help

.PHONY: help env install install-win install-mac start stop restart check check-win check-mac ps logs test docker-build reset

help:
	@echo "my-mall commands"
	@echo "  make install      Install local development dependencies (Windows/macOS auto-detect)"
	@echo "  make start        Build images and start all services with Docker Compose"
	@echo "  make stop         Stop and remove containers (MySQL data volume is kept)"
	@echo "  make restart      Restart the deployment"
	@echo "  make check        Wait for and verify web, agent-service, mall-service and MySQL"
	@echo "  make ps           Show container status"
	@echo "  make logs         Follow service logs"
	@echo "  make test         Run local tests and the web production build"
	@echo "  make reset        Remove containers AND the local MySQL data volume"

env:
	@$(ENV_SCRIPT)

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

start: env
	$(COMPOSE) --env-file "$(ENV_FILE)" up -d --build --wait

stop: env
	$(COMPOSE) --env-file "$(ENV_FILE)" down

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

ps: env
	$(COMPOSE) --env-file "$(ENV_FILE)" ps

logs: env
	$(COMPOSE) --env-file "$(ENV_FILE)" logs -f --tail=200

test:
ifeq ($(PLATFORM),windows)
	$(PS) -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1
else
	bash scripts/test.sh
endif

docker-build: env
	$(COMPOSE) --env-file "$(ENV_FILE)" build

reset: env
	$(COMPOSE) --env-file "$(ENV_FILE)" down -v --remove-orphans

