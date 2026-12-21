---
name: author_playbooks
description: Author or change a playbook definition — where playbook YAML is loaded from (overridable_playbooks in cwpilot.yaml), the file shape (cwpilot play playbooks --schema), the expression vocabulary (--subs), and how to check it with play playbooks and play debug without creating a run.
---

Load when writing a new playbook or editing an existing definition. For running or stepping
one, load `playbooks`; for running a WorkNode, `execute_work`.

# Authoring playbooks

## Look it up, don't memorize it

The CLI describes the playbook platform itself; read it live instead of relying on this page.

```bash
cwpilot play playbooks --schema    # the file shape: every key of a playbook, its steps, transitions, ...
cwpilot play playbooks --subs      # the expression vocabulary (add --json to either for structured output)
cwpilot play playbooks <id>        # a worked example: params, start step, every step of one playbook
```

Three questions, three sources: **what can I write** (`--schema`), **what can I reference in an
expression** (`--subs`), **what does a real one look like** (`<id>`). If `--schema` is rejected as
an unknown argument, the installed cwpilot predates it: take the file shape from the worked example
and the load check below, and update cwpilot when you can.

`--schema` lists every key a playbook file accepts, grouped by the object it belongs to: the file
itself (`id`, `label`, `params`, `start`, `steps`, `import`, `text`, `policy`, ...), a step
(`instruct`, `next`, `handoff`, `fact_schema`, `user_input`, `actions`, `close_out_eligible`, ...),
a transition, a `fact_schema` entry and a param. Each field shows its type, whether it is required,
and what it means. With `--json` it is a JSON Schema. An undeclared key stops the file loading
entirely, so write only keys that appear there.

`--subs` lists everything a playbook can reference:

- the auto-supplied `{param}` placeholders, usable in `instruct` text and as `.params.*` in predicates;
- the fields a predicate can read (`.node`, `.facts`, `.params`, `.run`, `.step_attempts`, `.settings`, ...);
- the predicate functions (`exists`, `forall`, `list_contains`, `regex_search`, age checks, ...);
- the special `fact_schema` keys (`evidence_kind`, `computes`, `derive`, `allow_repeated`);
- which step fields accept a literal bool or a predicate (the predicate slots).

Use only names that list shows. A predicate that calls a function it does not list will not
evaluate the way you expect.

The CLI also reveals the schema of a run, which is what `.run`, `.facts` and `.params` read at run time:

```bash
cwpilot patch --list-models                 # every model type the CLI can describe
cwpilot patch --schema-paths PlaybookRun    # JSON-pointer paths and types of a run (facts, params, step history)
```

A playbook *definition* is YAML loaded from disk, not a stored document, so it is not one of
those types: its schema is `play playbooks --schema`, not `patch --schema-paths`.

Work in this order:

1. List playbooks and read the closest existing one (`play playbooks <id>`).
2. Read `--schema` for the keys you will write and `--subs` for the predicates and fields you
   intend to use.
3. Write the file in a listed folder (below).
4. Load-check it, then step it with `play debug` and supplied facts (see *Check it*).

## Where playbooks come from

`overridable_playbooks:` in `cwpilot.yaml` — the project's file if there is one, else
the plugin's. It lists **folders**; every `.yaml` in each is a playbook.
File name should correspond to the playbook's `id`.

```yaml
overridable_playbooks:
  - playbooks
```

- The YAML file's **name is its id**: `implement_work.yaml` defines `implement_work`.
- Relative paths resolve against `cwpilot.yaml` itself, not the cwd.
- **Order is precedence and the last entry wins** — a later folder declaring the same id
  overrides the earlier one. That is what *overridable* means; there is no `standard` tier.
- Adding a playbook is dropping a file into a listed folder. No config edit, no registration.
- Overriding a shipped playbook replaces it for the whole project. Prefer a new id unless
  replacing the behavior is the point.

## The file: audit_dependencies.yaml

```yaml
id: audit_dependencies          # == filename
label: Audit third-party dependencies
description: One or two sentences on what this is for.
version: 1.0.0
visibility: user_facing
params:                         # required at bind time; node_path is always bound
- node_path
start: scan
steps:
  scan:
    step_id: scan
    label: Scan the manifests
    instruct: |-
      Scan the manifests under {node_path} and list every outdated dependency.

      Set facts: `findings_count`.
    fact_schema:
      - name: findings_count
        type: int
        description: How many outdated dependencies were found.
    next:
      finish:
        when: the scan finished
        predicate: exists(.facts.findings_count)
  finish:
    step_id: finish
    label: Report
    instruct: 'Summarise the findings.'
    next: {}                    # no transitions == terminal
```

The example uses only `exists(...)` to stay short. Real gates combine the functions from
`--subs`: for instance `.step_attempts.<step> < 3` bounds a retry loop, and `forall` checks
every item of a list fact.

## Data binding: what a step can read, and what it writes back

A definition is bound to data when a run starts, and every step sees that data through one
context that is rebuilt on each evaluation (`play show`, `play advance`, `play debug`). Nothing is
copied onto the run beyond its params, facts and step history. The full lists are in `--subs`; this is how the
pieces fit.

**Params.** `play from-node <node_path>` sets `source` and `node_path` (the same value);
`provider_id` is always set. Declare the rest under `params:` as a bare name (required) or
`{name, required, description, default}`. A missing required param stops the run at start with
`preflight failed: missing required param(s)`; bind it with `--param name=value`.

**`{name}` in `instruct` and `text:` entries** resolves in this order: a run param, then a scalar
(str/int/float/bool) key of the context, then another key of the same step's `text:` map.
An unknown name is left as written, so a typo shows up verbatim in `play debug`. Facts are
not substituted into prose: read them in a predicate (`.facts.x`). The same
`{param}` expansion applies inside predicates, which is how
`.settings.models.{provider_id}.list.model` works without hardcoding a provider.

**Extra context keys.** Declare named `bindings:` on the playbook to expose a JSON-pointer
doc value (or a `{params.x}` lookup) to every predicate by key. Use the step's `success_fact`
on an action to record its outcome as a fact, and read that fact in `next` predicates
(`.facts.x`). Playbook and step YAML that uses the retired per-step or per-playbook
file-binding keys fails strict validation.

**Writing back.** Facts accepted by a step are declared in its `fact_schema`. Add
`evidence_kind` plus `evidence_role` to copy a fact onto the WorkNode's evidence at close-out,
`persist: true` to keep it as a generic step record, `derive` to compute it from the context,
and `computes` for a timestamp marker. Step actions take `argv` placeholders `{cwpilot}`,
`{run.id}`, `{run.heartbeat_key}`, `{step.id}`, `{action.id}`, `{source.id}`, `{plugin_data}` and
`{params.NAME}`.

Check a binding before relying on it: `cwpilot play debug <id> --at <step> --param node_path=… --fact k=v`
renders the step and shows each gate as `✓ TRUE` or `✗ FALSE`. For example,
`play debug implement_work --at verify --param node_path=<work path>` leaves
`{constraint_check_instruction}` unexpanded and shows the gate on `.check_results.passed` as
`✗ FALSE` until that binding resolves.

## Check it, without creating a run

```bash
cwpilot play playbooks audit_dependencies          # loads it the way the system does — the validity check
cwpilot play debug audit_dependencies --at scan \
  --param node_path=/graph --fact findings_count=3 # render one step and evaluate its gates
```

`cwpilot play debug` steps the DEFINITION: it substitutes `{param}` into the `instruct`, and
computes each transition's predicate against the `--fact`/`--node` you supply, so you can see
a gate say `✓ TRUE` before you author against it. `--at` picks the step (default: the start
step). It writes nothing unless you pass `--run-id`, which persists step history to a run.

## Rules of the format

- **`Playbook` is a strict model.** An undeclared top-level key stops the file loading
  *entirely*. Per-playbook or per-step settings go in the `policy` bag, which exists for that.
- **Name the terminal step `finish`** — it closes out in one fewer `advance` than any other name.
- **`handoff: true`** on a step makes the run spawn a fresh sub-agent for that one step. Use it
  where fresh context matters — an entry step, or verification that must not be self-certified.
- **`close_out_eligible: true`** lets a walk leave that step without a fresh call. Set it only
  where the gating fact is genuinely verified, never merely asserted.
- **A defaults base** (such as `subagent_handoff`) declares no steps and is named by a step's
  `import:`. It is listed by `cwpilot play playbooks` but is not runnable.
- **Write `instruct` for the agent that will read it.** It is rendered by the CLI at run time, so
  name the facts the step must set and keep it independent of any one project's layout.
