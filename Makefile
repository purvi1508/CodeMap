
.DEFAULT_GOAL := help

PYTHON ?= python

.PHONY: help clean clean-results clean-runs clean-all test check

help:
	@echo "CodeMap — Available commands"
	@echo ""
	@echo "  make clean          Remove cache and build files"
	@echo "  make clean-results  Remove generated analysis results"
	@echo "  make clean-runs     Remove saved experiment runs"
	@echo "  make clean-all      Remove all generated outputs and caches"
	@echo "  make test           Run unit tests"
	@echo "  make check          Check Python syntax and run tests"

clean:
	@echo "Cleaning cache and build files..."
	@find . \
		\( -name '.git' -o -name '.venv' \
		-o -name 'venv' -o -name 'node_modules' \) -prune -o \
		\( -name '__pycache__' \
		-o -name '.pytest_cache' \
		-o -name '.mypy_cache' \
		-o -name '.ruff_cache' \
		-o -name '.ipynb_checkpoints' \
		-o -name '.sass-cache' \
		-o -name '.eslintcache' \
		-o -name '.DS_Store' \
		-o -name '*.pyc' \
		-o -name '*.pyo' \
		-o -name '*.pyd' \
		-o -name '*.egg-info' \) \
		-prune -exec rm -rf {} +
	@rm -rf build/ dist/
	@echo "Cache cleanup complete."

clean-results:
	@echo "Removing generated CodeMap analysis results..."
	@rm -rf codemap/
	@rm -rf diagrams/
	@rm -rf diagrams_filtered/
	@echo "Generated results removed."

clean-runs:
	@echo "Removing saved experiment runs..."
	@rm -rf runs/
	@echo "Saved runs removed."

clean-all: clean clean-results clean-runs
	@echo "Complete cleanup finished."

test:
	@$(PYTHON) -m unittest discover -s tests -v

check:
	@$(PYTHON) -m compileall -q src setup.py
	@$(PYTHON) -m unittest discover -s tests -v
	@echo "All checks passed."
