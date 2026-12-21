---
name: playbooks
description: Basic playbook mechanics — a Playbook is a YAML step graph, a PlaybookRun is one execution of it. How to list and read playbooks (cwpilot play playbooks), start one (play create nodeless, play from-node bound to a node), and step it (play show --step, play advance --fact). Running a WorkNode is in execute_work; writing a playbook is in author_playbooks.
---

# Playbooks

A **Playbook** is a step graph defined in YAML. A **PlaybookRun** is one execution of it,
persisted in the graph document. You reference a playbook by its `playbook_id`.

> **WorkNodes are not run from here.** Queue entries, approval, dispatch and close-out live in
> `execute_work` (and `enqueue_work`) and win on any disagreement. To write or change a
> playbook definition, load `author_playbooks`.

## Principles

- **The CLI owns state.** Transitions, gates and facts are its job — never hand-patch a run.
- **The step's `instruct` is the instruction.** Read it from the CLI, not from the YAML.
- **One `advance` per step actually performed.** Each call asserts "I did that step" and
  carries that step's facts. Never loop it.
- **Facts drive transitions.** `--fact K=V` persists; predicates evaluate against those facts.
- **A `predicate` is a hard gate** — false means the advance is rejected, and it is right to be.
  A `when:` alone is a soft gate you judge in-session.
- **Discover, don't memorize.** Playbook ids and params come from the CLI, not from docs.

## Listing and reading playbooks

```bash
cwpilot play playbooks                  # every resolvable playbook: id, label, description
cwpilot play playbooks <playbook_id>    # one playbook: params, start step, every step
```

The first is the live registry — the source of truth over any list written down. The second
self-describes a playbook end to end, including which params are required. `--json` on either.
A name that appears in the list but declares no steps (a defaults base that others `import:`)
is not runnable; starting it is refused.

## Running one

**Two entry points, and which one is right depends on whether the playbook is *about* a node.**

```bash
# A playbook parameterized entirely by its own params (a guidance or utility playbook):
cwpilot play create --playbook <id> [--param K=V ...]

# A playbook about a node:
cwpilot play from-node <node_path> --playbook <id> [--param K=V ...] [--mode auto|subagent|inline|fork]
```

Don't make a nodeless playbook borrow an unrelated node: `from-node` binds the run to it and
its evidence trail then points at work it never touched. `cwpilot play create` exists for exactly that
case — it is nodeless, performed by the current session, and skips the queue entirely. It has
no `--mode` option.

`from-node` branches on the source node's `kind`. A WorkNode goes through the queue and the
approval gate rather than starting a run directly: use `execute_work`. Any other node starts an
operational PlaybookRun directly in `running`, with no queue and no lane.

Required params are enforced at start — omit one and it fails before the first step renders.

Then step it:

```bash
cwpilot play show <run_id>            # where the run stands, and what facts advance it
cwpilot play show <run_id> --step     # the current step's instruct — show alone does NOT print it
cwpilot play advance <run_id> --fact K=V ...
```

`advance` picks the single valid transition and errors on none or several. The final `advance`
completes the run and records its evidence; there is no separate "complete" verb.

The run id is printed when the run is created; its short 8-hex tail works everywhere the full
id does. Don't derive it — read it back with `cwpilot play show`.

`facts` records facts on a run without advancing it; it works for nodeless and node-bound runs.
`fail`, `resolve`, `park`, `restore`, and `force-complete` are lifecycle or recovery
operations: check their current CLI instructions and the session mode (`session`) before using
them. The play CLI help is the authoritative verb list.

`cwpilot play debug <playbook_id>` is the odd one out: it steps a playbook DEFINITION, with no
run and no writes. It is for authors; see `author_playbooks`.
