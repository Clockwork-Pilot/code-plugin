# Clockwork-Pilot plugin

A bring-your-own-agent work execution system for coding agents. It persists knowledge of the project in a local,
transactional document and steers the agent through execution: capturing
units of work, managing approvals, dispatching tasks to parallel multi-step pipelines,
gating work completion behind review (or returning work for bigger-model escalation), and keeping
proof at every step. Everything stays local; no data is shared externally.

**Claude Code** and **Codex** are supported. Start with the [README](README.md) for the
user-facing overview and installation instructions; this guide covers the source checkout,
developer workflow, architecture, and release details.

## Developer setup

- The plugin adds skills and hooks; the `cwpilot` command they rely on is installed
  separately.
- On first use, the SessionStart hook offers a one-line installer command, and the
  `cwpilot:getting-started` skill guides the agent through setup.
- The installer is not run silently. Linux (x86_64) and macOS are supported.

For plugin installation and platform support, see the [README](README.md#supported-platforms).

## Documentation

- [`cli_stubs/README.md`](cli_stubs/README.md) — reference implementations of each hook
  event's contract.
- [`contract/README.md`](contract/README.md) — provider dataset parameterizations,
  Make targets, and coverage settings.
- The sections below cover plugin architecture, configuration, and release details.

---


## Hook architecture

The manifests in `plugin/hooks/` define each provider's hook events. Every entry calls the
same entrypoint:

```
${CLAUDE_PLUGIN_ROOT}/dist/run-hook.sh <handler_name>
```

`plugin/dist/run-hook.sh` is a plain shell shim. It runs the hookrunner binary installed
for this plugin's version, and otherwise falls back to running the same handlers from
source. It never downloads anything (see
[Resolving binaries](#resolving-binaries)).

1. `<versions dir>/hookrunner-v<plugin version>/hookrunner` — a precompiled `hookrunner`
   built by the Nuitka release flow.
2. Otherwise `python3 -m hooks <handler_name>` from the `plugin/` directory, which routes
   into `plugin/hooks/<handler_name>.py` via `plugin/hooks/__main__.py`.

The source fallback requires Python 3.10 or newer. An end-user install can use the
compiled binary instead. Currently supported target platforms:
**Linux (x86_64)** and **macOS**. Windows is not supported yet.

### Configuring

#### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `CLAUDE_PLUGIN_ROOT` / `PLUGIN_ROOT` | none — required | Plugin directory. Claude Code sets `CLAUDE_PLUGIN_ROOT`; Codex sets `PLUGIN_ROOT`. Read by `plugin/dist/run-hook.sh` and `plugin/src/config.py`. |
| `CLAUDE_PLUGIN_DATA` / `PLUGIN_DATA` | none — required by hook code that persists data | Plugin-owned data directory. `CLAUDE_PLUGIN_DATA` takes precedence. The shipped hook CLI config supplies both names to configured commands. |
| `CWPILOT_PLUGIN_LOG_FILE` | unset | Optional override for the hook log path. By default logging uses the plugin data directory. |
| `CWPILOT_PLUGIN_DEV_LOG_PAYLOADS` | unset | Set to `1` only while debugging to include detailed hook and CLI payloads in logs. By default logs omit payload values and include event context and payload byte lengths. |
| `CHANGES_TRACKER_DIR` | `<project root>/.changes-tracker` | Where the file-change tracker persists state. `<project root>` is `config.PROJECT_ROOT`, resolved as below — not an environment variable of that name. |
| `CLAUDE_PROJECT_DIR` | Codex hook `cwd` when absent | Project root, set by Claude Code; Codex provides the hook working directory to `plugin/src/config.py`. |
| `CWPILOT_PROJECT_ROOT` | `{project_root}` from `plugin/cw-plugin-cli-hooks.json` | Project root passed to configured CLI calls. |

#### Project-specific behavior: `cw-plugin-cli-hooks.json`

The one file a consuming project actually edits. It maps each hook event name to the
command this plugin shells out to when that event fires:

```json
{
  "hook_cli_calls": {
    "call_on_stop_hook": {
      "timeout": 300,
      "cmd": ["{cwpilot_bin}", "hook", "stop", "--doc", "{project_root}/executable_graph.k.json"]
    }
  }
}
```

- Each event maps to an object with `cmd` (the argv list) and an optional `timeout` in
  seconds. Omit `timeout` and the call uses `CLI_CALL_TIMEOUT_SECONDS`, which is sized
  for a heartbeat stamp: abandoning one of those is right, because a late stamp is
  worthless. A call that is a **decision** rather than a stamp should say so — abandoning
  `call_on_stop_hook` does not skip a stale write, it allows the stop it was meant to
  gate.
- A bare argv list (the pre-release shape) is **not** accepted: a file still written that
  way leaves every event unwired, rather than half-working with its timeouts ignored.
- An event omitted from the file is left unwired — the file is the whole
  configuration, not an overlay.
- A sibling top-level **`env`** block adds variables to the environment of every
  configured call. It is a *merge* over the hook process's own environment, so `PATH`,
  `HOME` and the harness's `CLAUDE_*` variables still reach the CLI:

  ```json
  {
    "env": {
      "CWPILOT_PROJECT_ROOT": "{project_root}",
    },
    "hook_cli_calls": { }
  }
  ```

- Only **load-time** placeholders belong in `env` — `{plugin_root}` / `{project_root}`,
  whose values always exist. `{run_id}` / `{agent_id}` must stay in `cmd`: they can be
  absent, and `_fill` answers an absent one by abandoning the whole call rather than
  recording a fact against a run literally named `{run_id}`. That check reads `cmd`
  only, so a call-time placeholder hidden in `env` would slip past it.
- `{plugin_root}` / `{project_root}` are substituted at *load* time so a shipped file
  stays relocatable across machines; `{run_id}` / `{agent_id}` are substituted at *call*
  time by `plugin/src/hook_cli_calls.py`.
- The location is fixed at `cw-plugin-cli-hooks.json` in the plugin checkout
  (`HOOK_CLI_CALLS_FILE` in `plugin/src/config.py`) — there is no environment override; edit
  that file to point the events at your project's CLI. The shipped file wires every
  event to `{project_root}/bin/*`, i.e. the consuming project's own binaries.
- Full event list, stdout/exit-code conventions per event, and per-event notes are
  documented in the comment block above `HOOK_CLI_EVENTS` in `plugin/src/config.py`.

See [`cli_stubs/README.md`](cli_stubs/README.md): each script there is a runnable no-op
that documents one event's argv/stdout contract in its header, and
`cli_stubs/hook_cli_calls.json` is an example wiring that points every event at those
stubs — copy it over `cw-plugin-cli-hooks.json` for a checkout that runs end to end
before any real CLI exists.

#### Root resolution, and why this plugin stores nothing

Every Python hook module runs inside a **hook subprocess**. Claude Code supplies
`CLAUDE_PROJECT_DIR` / `CLAUDE_PLUGIN_ROOT`; Codex supplies `PLUGIN_ROOT` and the hook
working directory is the project-root fallback. `plugin/src/config.py` resolves these
values from the environment and hook input. The plugin persists no session state of its own.

The plugin hands both roots to `call_on_session_start` as arguments instead:

```json
"cmd": ["{plugin_root}/bin/cwpilot", "hook", "session-start",
        "--doc", "{project_root}/executable_graph.k.json",
        "--project-root", "{project_root}", "--plugin-root", "{plugin_root}"]
```

Two writers of one file disagree sooner or later, and the layout belongs to whoever
reads it.

##### Notes for a consuming project

The arguments — not the inherited environment — are what mark a call as
**hook-originated**. Both are true of that invocation and of no other: it was started by
a hook, and its roots came from the harness. A CLI run the user or the model starts
directly inherits neither. So:

- **Prefer better-attested sources when reading.** An explicit `--doc`, then
  `CWPILOT_PROJECT_ROOT` declared in the project's own `.claude/settings.json` `env`
  block, then an upward search from `cwd` for the document. The name is namespaced on
  purpose: a bare `PROJECT_ROOT` is common in Makefiles, `direnv`, and CI images, and a
  stray one would outrank everything below it by accident.
- **Validate whichever source wins**: the resolved root must actually contain the
  document. That turns a wrong answer into a visible error instead of a silent redirect.


#### Building the hookrunner

The release workflow builds one native binary for each supported target. Linux x86_64
uses Docker and a manylinux 2.28 toolchain to produce a portable artifact; macOS arm64
uses a native Apple Silicon runner because Nuitka cannot cross-compile. Both builds use
`requirements-build.txt`, which includes the runtime requirements and Nuitka.

To build locally:

- **Linux x86_64:** install Docker, then run `bash scripts/build-linux.sh`. The script
  builds the pinned toolchain and hookrunner images, then writes
  `plugin/bin/linux-x86_64/hookrunner`.
- **macOS arm64:** install Xcode Command Line Tools and Python 3.11 or newer, then run
  `bash scripts/build-darwin.sh`. It creates a temporary virtual environment, installs
  `requirements-build.txt`, and writes `plugin/bin/darwin-arm64/hookrunner`. This must run
  on an Apple Silicon Mac; it does not use Docker.

The GitHub workflow follows these same scripts: `build-hookrunner.yml` runs the macOS
build on `macos-14` and the Linux build on `ubuntu-latest`.


#### Smoke-checking a source checkout

```sh
echo '{}' | CLAUDE_PLUGIN_ROOT="$PWD" \
  ./plugin/dist/run-hook.sh handler_stop
```

Should exit 0. It prints the `call_on_stop_hook` command's JSON response if that event
is wired to something this machine has; with the shipped wiring (the consuming project's
`bin/`, absent here) it prints nothing and still exits 0 — every hook fails soft.

Build outputs under `plugin/bin/` are gitignored and should not be committed.
`plugin/dist/run-hook.sh` is tracked source.

#### Contract datasets and coverage

The provider contract datasets live in `contract/datasets/codex.json` and
`contract/datasets/claude.json`. Run them separately with `make -C contract codex` or
`make -C contract claude`. `make -C contract coverage` runs both datasets, combines
coverage from those runs, and enforces the configured threshold. Unit-test coverage is
not included. Use `make -C contract html_coverage` to write an HTML report.

Each dataset `cases` entry is a provider hook input. It can include `environment`,
`project_files`, and ledger fixtures; `expected.calls` records the complete CLI argv
observed when that hook runs. The reader turns those entries into Open
Contract predicates over the calls captured by the isolated recorder. Both provider
datasets must exercise every configured CLI call in `plugin/cw-plugin-cli-hooks.json`.
Provider manifest entries that do not dispatch a configured CLI call are outside this
contract. The active WorkNode runs both datasets with coverage threshold `0`, so source
coverage percentages do not gate this hook-call contract.

The Make variables below can be supplied on the command line or through the environment:

| Variable | Default | Purpose |
|---|---|---|
| `PYTHON` | `/home/node/venv/bin/python` | Python interpreter used by the contract runner. |
| `OPEN_CONTRACTS` | `/open-contract/contract-runner/python/src` | Open Contracts runner source root. |
| `PREDICATES` | `/open-contract/bootstrap-contracts/predicates/python/src` | Open Contracts predicates source root. |
| `CONTRACT_COVERAGE_FAIL_UNDER` | `100` | Optional minimum for the coverage report; set to `0` to run datasets without a coverage gate. |
| `COVERAGE_FILE` | unique temporary file under `/tmp` | Set a path to keep coverage data at a chosen location; otherwise the temporary data is removed after the run. |
| `REPORT_DIR` | `/tmp/plugin-contract-coverage-html` | Output directory for `html_coverage`. |
| `QUIET` | `1` | Set to `0` to show each contract case result for `codex` and `claude`. |

For example, to use external source checkouts and leave the combined data file at a
known path:

```sh
make -C contract coverage \
  OPEN_CONTRACTS=/open-contract/contract-runner/python/src \
  PREDICATES=/open-contract/bootstrap-contracts/predicates/python/src \
  CONTRACT_COVERAGE_FAIL_UNDER=0 \
  COVERAGE_FILE=/tmp/plugin-contract.coverage
```

`REPORT_DIR` also accepts an alternate path when running `html_coverage`. The HTML report
is only generated by that target; the regular `coverage` target creates no repository
artifacts.

### Resolving binaries

The plugin never downloads or installs a binary. **`install.sh`** (served at
`install.clockwork-pilot.com`, source in the cwpilot-release repo) is the only thing that
puts one on disk; the plugin only looks. Both binaries live in one shared directory,
`$CWPILOT_VERSIONS_DIR` (default `~/.local/share/cwpilot-versions`):

```
v<X.Y.Z>/cwpilot                    cwpilot, from cwpilot-release
hookrunner-v<X.Y.Z>/hookrunner      the plugin's hookrunner, from code-plugin
```

Each binary carries its own RSA-SHA256 signature, appended as a trailer
(`<payload> <signature> <4-byte length> CWPSIG01`; written by `scripts/sign-embedded.sh`
in the release workflows). There is no separate `.sig` and no key stored in the versions dir.

| Binary | Install | Where the plugin looks |
|---|---|---|
| both (what SessionStart recommends) | `curl -fsSL install.clockwork-pilot.com \| sh -s -- <plugin version>` | cwpilot: newest `v<major>.<minor>.*` of **this plugin's own** major.minor; hookrunner: `hookrunner-v<plugin version>`, exactly |
| cwpilot only | `curl -fsSL install.clockwork-pilot.com \| sh -s -- cwpilot [<major.minor>]` | newest patch of that family (an exact patch is rejected) |
| hookrunner only | `curl -fsSL install.clockwork-pilot.com \| sh -s -- hookrunner <plugin version>` | as above |

hookrunner is optional: it is released under the plugin's own version, and without it the
hooks run from Python source (see above). SessionStart tells the user the one install
command; running a remote script is theirs to approve, never done silently from a hook.
cwpilot is a prerequisite and has no source fallback.

`plugin/src/binary_resolver.py` does the lookup (`find_cwpilot()`, `find_hookrunner()`) and
`plugin/dist/run-hook.sh` repeats the hookrunner half in shell, because it runs before any
Python is known to exist. **`$PATH` and `$CWPILOT_BIN` / `$HOOKRUNNER_BIN` are never
consulted**: hookrunner runs on every hook with nobody typing a command, and cwpilot is
what the PreToolUse guard (`plugin/src/cwpilot_guard.py`) lets the agent run, so neither may be
nameable from the environment.

#### Integrity

`binary_resolver.verify_signature(path)` re-checks an installed binary against the signature
embedded in it, using the public key **hardcoded in `plugin/src/binary_integrity.py`**
(`SIGNING_PUBLIC_KEY`): it ships with the plugin, not through the versions dir or the
installer. SessionStart does this for cwpilot and the PreToolUse guard re-checks it (once
per file change). A mismatch **or a missing/malformed trailer** counts as a failure — an
unsigned binary is unverified, so stripping the trailer is not a way to switch the check
off. Only a check that cannot run at all (no `openssl`) passes unverified. Rewriting the
versions directory is therefore not enough to get a binary accepted; the attacker would also
need the private key. This is not a defence against someone able to rewrite the plugin
itself.

**hookrunner is verified too, before it is run.** It sees every prompt and tool call, so
`plugin/dist/run-hook.sh` only `exec`s it once its embedded signature verifies; otherwise the same
handlers run from Python source and SessionStart tells the user. Hooks fire on every tool
call, so a good result is cached per (path, inode, size, mtime, ctime — nanosecond
precision) in the plugin data dir: a hit costs one `stat`. A miss runs
`plugin/dist/verify_binary.py`, which is deliberately standalone — stdlib only, no imports from
`plugin/src`, parseable as Python 3.7 — because it runs before the plugin (Python 3.10+) can be
imported, on whatever `python3` is on the machine. The key and the verification logic live
in `plugin/src/binary_integrity.py`, which `binary_resolver` and that script both use. If `python3`
or `openssl` is missing the check cannot run and the hookrunner runs (same fail-soft rule as
cwpilot).

The release workflows read the key from `plugin/src/binary_integrity.py` (no fetch from a branch), sign
as the last step, verify the artifact against it and smoke-test the signed file.
Rotating the key means shipping a
plugin release that carries the new one.


The version must equal both plugin manifests' version (`plugin/.claude-plugin/plugin.json`
and `plugin/.codex-plugin/plugin.json`), so the plugin can find `hookrunner-v<its
version>`; both workflows check this before doing anything.
