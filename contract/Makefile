PYTHON ?= /home/node/venv/bin/python
OPEN_CONTRACTS ?= /open-contract/contract-runner/python/src
PREDICATES ?= /open-contract/bootstrap-contracts/predicates/python/src
REPORT_DIR ?= /tmp/plugin-contract-coverage-html
CONTRACT_COVERAGE_FAIL_UNDER ?= 100
QUIET ?= 1
QUIET_FLAG = $(if $(filter 1 true yes,$(QUIET)),--quiet,)
export PYTHONPATH := $(CURDIR):$(OPEN_CONTRACTS):$(PREDICATES):$(PYTHONPATH)
export OPEN_CONTRACTS PREDICATES CONTRACT_COVERAGE_FAIL_UNDER
ifneq ($(strip $(COVERAGE_FILE)),)
export COVERAGE_FILE
endif

.PHONY: help codex claude coverage html_coverage
help:
	@printf '%s\n' \
	  'Targets: codex, claude, coverage, html_coverage' \
	  'Parameters: PYTHON=$(PYTHON)' \
	  '  OPEN_CONTRACTS=$(OPEN_CONTRACTS)' \
	  '  PREDICATES=$(PREDICATES)' \
	  '  CONTRACT_COVERAGE_FAIL_UNDER=$(CONTRACT_COVERAGE_FAIL_UNDER)' \
	  '  COVERAGE_FILE=$(if $(COVERAGE_FILE),$(COVERAGE_FILE),<temporary file under /tmp>)' \
	  '  REPORT_DIR=$(REPORT_DIR)' \
	  '  QUIET=$(QUIET)'
	@printf '%s\n' 'Override any parameter on the command line, for example:' \
	  '  make coverage CONTRACT_COVERAGE_FAIL_UNDER=0 COVERAGE_FILE=/tmp/plugin.coverage'

codex:
	$(PYTHON) -m open_contracts_runner run datasets/codex.json --reader reader:read_dataset --executor cli:evaluate $(QUIET_FLAG)

claude:
	$(PYTHON) -m open_contracts_runner run datasets/claude.json --reader reader:read_dataset --executor cli:evaluate $(QUIET_FLAG)

# Coverage is collected only while these provider datasets execute. Both targets
# combine the runs and enforce CONTRACT_COVERAGE_FAIL_UNDER; html_coverage also writes
# coverage.py's HTML. COVERAGE_FILE optionally selects a persistent coverage data file.
coverage:
	$(PYTHON) check_coverage.py --report-dir "$(REPORT_DIR)" --fail-under "$(CONTRACT_COVERAGE_FAIL_UNDER)"

html_coverage:
	$(PYTHON) check_coverage.py --report-dir "$(REPORT_DIR)" --fail-under "$(CONTRACT_COVERAGE_FAIL_UNDER)" --html
