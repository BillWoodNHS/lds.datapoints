# The same commands run on a laptop, in GitHub Actions and in Azure DevOps: the pipelines call
# these targets, so the checks cannot drift apart. `make ci` is the definition of done.
PYTHON ?= python3
BASE ?= origin/main
DBT := dbt --no-send-anonymous-usage-stats
COV := --cov=dpengine --cov-config=engine/pyproject.toml

.PHONY: help setup install hooks lint test generate check build build-sel build-incremental scope ci clean

help:            ## list targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

setup:           ## create .venv, install pinned tools and the git hooks
	$(PYTHON) -m venv .venv
	. .venv/bin/activate && $(MAKE) install hooks

install:         ## install pinned tools into the active environment
	pip install -r requirements-dev.txt

hooks:           ## install the pre-commit git hook
	pre-commit install

lint:            ## every lint hook on every file (ruff, sqlfluff, yamllint, hygiene, dpengine)
	pre-commit run --all-files --show-diff-on-failure

test:            ## engine tests with the coverage floor
	pytest engine/tests -q $(COV)

generate:        ## regenerate dpengine output after changing definitions or governance files
	dpengine generate

check:           ## generated files current, definitions and guards valid
	dpengine generate --check
	dpengine validate

# --full-refresh: every build starts again, so the incremental models (accounting at scale) and seeds
# whose columns changed never carry state from an earlier local build.
build:           ## build and test on DuckDB as nel, then compare declared sources with the SQL
	$(DBT) build --profiles-dir . --target dev --full-refresh
	dpengine validate --manifest target/manifest.json

build-sel:       ## build and test on DuckDB as sel
	$(DBT) build --profiles-dir . --target dev --full-refresh --vars '{dp_subscriber: sel}'

build-incremental: ## build the incremental accounting example twice and compare with a full build
	scripts/check-incremental.sh

scope:           ## one owner per change, with a CHANGELOG entry (BASE=origin/main)
	dpengine scope --base $(BASE) --require-changelog

ci: lint test check build build-sel build-incremental  ## everything CI runs except scope

clean:           ## remove build output
	rm -rf target logs dbt_packages
