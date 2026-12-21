# Plugin hook contract datasets

The contract runner exercises selected installed Codex and Claude hook entrypoints
using isolated project fixtures. It replaces the cwpilot executable with a recorder in
each fixture, so calls are observed without mutating the real project graph. The
recorder captures the argv the plugin actually sends; it does not validate that the
installed cwpilot parser accepts those arguments.

Each case in `datasets/codex.json` or `datasets/claude.json` is a parameterization with:

- `entry` and `input`: the provider hook event and its input payload;
- optional `environment`, `project_files`, `agent_ledger`, and `session_ledger`:
  per-case environment values and fixture state;
- per-case `environment` can select fixture outcomes such as
  `CWPILOT_CONTRACT_OPENSSL_EXIT_CODE=1` or
  `CWPILOT_CONTRACT_SIGNATURE_MODE=missing` to exercise rejected or absent signatures,
  `CWPILOT_CONTRACT_HOOKRUNNER_MODE=unsigned` for the hookrunner fallback, and
  `CWPILOT_CONTRACT_PATH_CWPILOT=1` to make the verified binary resolve by name;
- `expected.calls`: authored event names and complete argv vectors. The reader checks
  each vector against the literal structure in `cw-plugin-cli-hooks.json` without
  substituting a separate values map, then converts the calls into an Open Contract
  predicate. During execution, that predicate checks each observed event,
  every argv element, the recorder exit code, and that no extra calls or arguments
  appeared. Stable arguments such as model, run ID, agent ID, empty optional values,
  and the activity timestamp are recorded literally. The isolated hook process uses a
  fixed contract clock so timestamps stay repeatable. Only checkout-specific paths
  (`{cwpilot_bin}` and `{project_root}`) are normalized.

The completeness check requires every configured CLI call ID in
`cw-plugin-cli-hooks.json` to be exercised by each provider dataset. It does not require
every provider manifest entry; entries that do not dispatch a configured CLI call are
outside this contract. Add provider cases when a hook input exercises a configured CLI
call in another way. Each case runs in a fresh temporary project, so fixtures from one
case do not affect another. Standalone helper and storage API probes are not provider
hook cases and do not count toward this contract.

## Make targets

Run one provider or the combined coverage check:

```sh
make -C contract codex
make -C contract claude
make -C contract coverage CONTRACT_COVERAGE_FAIL_UNDER=0
make -C contract html_coverage REPORT_DIR=/tmp/plugin-contract-html
```

Run `make -C contract help` to display the active parameters. They can be set in the
environment or on the command line:

| Parameter | Default | Purpose |
|---|---|---|
| `PYTHON` | `/home/node/venv/bin/python` | Contract runner interpreter. |
| `OPEN_CONTRACTS` | `/open-contract/contract-runner/python/src` | Open Contracts runner source root. |
| `PREDICATES` | `/open-contract/bootstrap-contracts/predicates/python/src` | Predicate source root. |
| `CONTRACT_COVERAGE_FAIL_UNDER` | `100` | Optional minimum for the coverage report; set to `0` to run datasets without a coverage gate. |
| `COVERAGE_FILE` | unique temporary file under `/tmp` | Optional persistent coverage data path. |
| `REPORT_DIR` | `/tmp/plugin-contract-coverage-html` | HTML report destination. |
| `QUIET` | `1` | Set to `0` to print every case result. |

The active WorkNode constraint sets `CONTRACT_COVERAGE_FAIL_UNDER=0`. It still executes
both provider datasets and their call predicates, while coverage percentage is excluded
from acceptance. `COVERAGE_FILE` can preserve the coverage data; otherwise the runner
removes its temporary data when it exits.
