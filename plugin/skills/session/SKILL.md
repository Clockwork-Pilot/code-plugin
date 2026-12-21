---
name: session
description: Inspect and change the creative and playbook session modes.
---

Use this skill when the user asks to inspect, enable, or clear a session mode, or asks which
session mode permits a particular action. Session mode is session-scoped and separate from
the state of a WorkNode, queue entry, or PlaybookRun.

## Session modes

- **Default** is the normal operating mode. It is active when no session profile is set.
- **Creative** is for graph planning and explicitly requested operational work. Work and Design
  management actions are available, and queue operations can be explicit. Automatic queue
  dispatch and triage from `pull` remain suppressed; ready WorkNodes are held until creative
  mode is cleared.
- **Playbook** permits explicitly selected operational playbooks except `implement_work`.
  WorkNode execution remains on the standard approval and queue path.

Check the live mode with `cwpilot session show`; do not infer it from the user's request or from
the existence of an active run. Do not clear or change a mode unless the user asks.

## Playbooks and session mode

There is no separate `playbook` session mode argument to `play create`; `playbook` is a session
profile. A PlaybookRun is an execution record with its own state; starting or advancing one does
not change the session mode. The `--mode` option accepted
by some `play from-node` commands selects how an eligible WorkNode run is executed (`auto`,
`subagent`, `inline`, or `fork`); it is not a session profile.

Creative and playbook sessions may explicitly start supported playbooks. Check the playbook
CLI instructions and current mode before acting:

- `cwpilot play create --playbook <id>` starts a nodeless operational run directly.
- `cwpilot play from-node <node-path> --playbook <id>` binds a run to a graph node. For a
  WorkNode, this creates a QueueEntry; the PlaybookRun starts only after that queue entry is
  advanced. A non-work node starts an operational PlaybookRun directly.
- `implement_work` is not started through these play commands. WorkNode execution follows the
  approval and queue flow in `execute_work`.

In creative mode, queue changes must be explicit; `pull` does not dispatch the entry
automatically. Do not treat permission to run a playbook as permission to bypass WorkNode
approval or queue rules.

## Commands

```bash
cwpilot session set creative    # or: playbook
cwpilot session show            # prints the active mode, or "default"
cwpilot session clear           # returns to default, including from creative/playbook mode
```

The verbs are `set`, `show`, and `clear` directly; there is no `mode` subcommand prefix.
