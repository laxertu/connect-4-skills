# Shortcuts for the Docker setup: `make help` lists them.

COMPOSE := docker compose

LEVEL ?= hard
MODS ?= dual_colors
RULES = $(if $(strip $(MODS)),with these mods: $(MODS),with classic rules)
PROMPT ?= Play a game of Connect 4 against the $(LEVEL) computer, $(RULES). Play to the end, then tell me the result in one line.

.DEFAULT_GOAL := help
.PHONY: help install play uninstall check-key check-server

help: ## List the shortcuts
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'
	@echo
	@echo "  play options: LEVEL=easy|medium|hard (default $(LEVEL)), MODS=dual_colors or empty for classic"
	@echo "  (default $(MODS)), HEADLESS=1 for a one-shot game without chat, PROMPT=\"...\" for your own request."

install: .env ## Build the image (creates .env from .env.example if missing)
	$(COMPOSE) build
	@echo
	@echo "Installed. Set GEMINI_API_KEY in .env if not done yet, start a connect4-api server, then: make play"

.env:
	cp .env.example .env
	@echo "Created .env: set GEMINI_API_KEY in it."

play: check-key check-server ## Launch Gemini and have it play a game
	$(COMPOSE) run --rm $(if $(HEADLESS),-T gemini -p,gemini -i) "$(PROMPT)"

uninstall: ## Remove the image and containers (keeps .env and this folder)
	$(COMPOSE) down --rmi all --volumes --remove-orphans
	@echo
	@echo "Uninstalled. .env, which holds your API key, is still here: delete it yourself if you want."

check-key:
	@[ -n "$$GEMINI_API_KEY" ] || grep -qE '^GEMINI_API_KEY=[^[:space:]]+' .env 2>/dev/null \
		|| { echo "No Gemini API key: set GEMINI_API_KEY in .env (run 'make install' to create it)."; exit 1; }

# Checked from inside the container: that's where the server address must work
check-server:
	@$(COMPOSE) run --rm -T --entrypoint python gemini -c "import os, sys, urllib.request; \
		url = os.environ['C4_URL']; \
		urllib.request.urlopen(url + '/health', timeout=5)" 2>/dev/null \
		|| { echo "No connect4-api server reachable at C4_URL (default: port 8000 on this machine)."; \
		     echo "Start one ('docker compose up -d' in connect4-api) or set C4_URL in .env."; exit 1; }
