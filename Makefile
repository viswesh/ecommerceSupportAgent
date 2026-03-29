.PHONY: setup db verify clean reset help

help:
	@echo ""
	@echo "  ShopHarness Agent Harness Workshop"
	@echo "  ==================================="
	@echo ""
	@echo "  make setup       Install dependencies and seed the database"
	@echo "  make verify      Check that everything is installed correctly"
	@echo "  make db          Reset the database to clean seed data"
	@echo "  make reset S=01  Reset a step to its original state (git)"
	@echo "  make reset-all   Reset all steps to original state"
	@echo "  make clean       Remove database and Python cache"
	@echo ""
	@echo "  To run the agent:"
	@echo ""
	@echo "    uv run python steps/00-baseline/agent.py tickets/ticket-02-small-refund.md"
	@echo ""

setup: db
	@echo "Installing Python dependencies with uv..."
	@uv sync
	@echo ""
	@echo "Setup complete. Run 'make verify' to check everything works."

db:
	@echo "Seeding ShopHarness database..."
	@rm -f db/shopharness.db
	@sqlite3 db/shopharness.db < db/seed-data.sql
	@echo "Database ready: $$(sqlite3 db/shopharness.db 'SELECT COUNT(*) FROM products') products, $$(sqlite3 db/shopharness.db 'SELECT COUNT(*) FROM customers') customers, $$(sqlite3 db/shopharness.db 'SELECT COUNT(*) FROM orders') orders"

verify:
	@echo ""
	@echo "  Checking setup..."
	@echo ""
	@printf "  Python:    "; uv run python --version
	@printf "  uv:        "; uv --version
	@printf "  SQLite DB: "; if [ -f db/shopharness.db ]; then echo "OK ($$(sqlite3 db/shopharness.db 'SELECT COUNT(*) FROM orders') orders)"; else echo "MISSING - run 'make setup'"; fi
	@printf "  .env file: "; if [ -f .env ]; then echo "OK"; else echo "MISSING - copy .env.example to .env"; fi
	@printf "  API key:   "; if grep -q "sk-ant-" .env 2>/dev/null && ! grep -q "your-key-here" .env 2>/dev/null; then echo "OK"; else echo "NOT SET - edit .env"; fi
	@printf "  Podman:    "; if command -v podman >/dev/null 2>&1; then echo "OK ($$(podman --version))"; else echo "NOT INSTALLED (needed from step 05)"; fi
	@printf "  Ollama:    "; if command -v ollama >/dev/null 2>&1; then echo "OK"; else echo "NOT INSTALLED (needed from step 05)"; fi
	@echo ""
	@if [ -f .env ] && grep -q "sk-ant-" .env 2>/dev/null && ! grep -q "your-key-here" .env 2>/dev/null; then \
		echo "  Ready. Start with:"; \
		echo "  uv run python steps/00-baseline/agent.py tickets/ticket-02-small-refund.md"; \
	else \
		echo "  Some items need attention. See above."; \
	fi
	@echo ""

reset:
	@if [ -z "$(S)" ]; then echo "Usage: make reset S=01 (resets a step) or make reset (resets everything)"; exit 1; fi
	@STEP=$$(ls -d steps/$(S)-*/ 2>/dev/null | head -1); \
	if [ -z "$$STEP" ]; then echo "Step $(S) not found"; exit 1; fi; \
	echo "Resetting $$STEP to original state..."; \
	git checkout -- $$STEP; \
	echo "Done."

reset-all:
	@echo "Resetting all steps to original state..."
	@git checkout -- steps/
	@echo "Done."

clean:
	@rm -f db/shopharness.db
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@echo "Cleaned."
