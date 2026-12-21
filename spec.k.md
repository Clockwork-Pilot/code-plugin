# Specification

## Overview

Specification description

## Feature contract_dataset_coverage
**Open Contract provider suites validate configured CLI hook calls through Codex and Claude hook inputs.**

**Goals:**
- Run selected Codex and Claude provider hook cases through the installed provider entrypoints.
- Require each provider dataset to trigger every configured CLI call in cw-plugin-cli-hooks.json and use Open Contract predicates to match each observed event and complete argv.
- Do not use plugin source coverage percentages or provider manifest entry completeness as acceptance criteria; set the WorkNode coverage threshold to zero so the constraint runs both datasets.

### Constraint contract_coverage_external_overrides

**Description:** Run both provider datasets and their CLI call predicates while collecting coverage. Caller and WorkNode environments can override source paths and the coverage threshold; the active WorkNode uses threshold 0 so source coverage is not an acceptance gate.

**Type:** Bash

**Command:**

```bash
make -C contract coverage html_coverage \
  OPEN_CONTRACTS="${OPEN_CONTRACTS:-/open-contract/contract-runner/python/src}" \
  PREDICATES="${PREDICATES:-/open-contract/bootstrap-contracts/predicates/python/src}" \
  CONTRACT_COVERAGE_FAIL_UNDER="${CONTRACT_COVERAGE_FAIL_UNDER:-100}"
```