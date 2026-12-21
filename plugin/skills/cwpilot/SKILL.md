---
name: cwpilot
description: Route cwpilot graph work to its focused skill and get live instructions with cwpilot pull.
---

# cwpilot

cwpilot persists project state in an ExecutableGraph. Use `cwpilot pull` as
steering when work has stopped and the next action is unknown; never pipe its output or
act on a partial rendering. If an active assignment is already known, continue it
directly—an identical Stop-hook prompt does not require another `pull`.

## Direct user requests take precedence

The user's explicit request takes precedence over a router-rendered next action. If it differs
from `cwpilot pull`, follow the request within the work, approval, and safety boundaries below;
surface the router conflict when useful.

This precedence does not bypass safety or approval boundaries. For a scoped repository-change
request, route through `create_work` and follow `/settings/enable_works_approval` to determine
whether to capture immediately or present inferred scope for review first. An outcome request
does not authorize bypassing the WorkNode flow. A direct request to create or capture work
authorizes capture regardless of that setting. When approval is enabled, render the captured
work's approval card and wait for the user's decision before assignment or execution. Likewise,
do not claim completion without real verification evidence.

## Frame work when it is the next decision

Do not infer a change request from a question or observation alone. When the user asks whether
something is feasible, how it works, or reports a concern without asking to change or track it,
answer that request directly. Do not search for, capture, or offer a WorkNode just because the
topic could lead to implementation.

Frame a work proposal when the user signals an outcome to build, fix, or track, or when deciding
whether to move from discussion into implementation is the next decision. Search existing
WorkNodes first. Reuse or amend an item with the same outcome; create a separate WorkNode for a
distinct outcome. A request raised during active work is separate by default; fold it into the
active WorkNode only when the user explicitly asks for that.

For an inferred outcome that needs confirmation before capture, present the complete proposal
first: a concise description, repositories, operation and exact target paths, verifiable goals,
and relevant checks. Then ask whether to capture it; do not create the WorkNode before the user
confirms. When capture is already authorized by an explicit create/capture request or the
approval setting, create the WorkNode first and show its complete card. If approval is enabled,
ask for approval only after showing that card. Capture authorization and assignment approval are
separate decisions; do not ask twice for capture.

Preserve useful context already present in the conversation or repository: affected behavior,
observed errors or examples, relevant paths, and any constraints or checks already discussed.
Ask only for facts needed to make the work executable that are still missing; do not ask the
user to repeat details already available or request details you already understand. If a required
decision or fact is still missing, state what is waiting and why.

Load the focused skill for the action:

- `executable_graph` for graph identity, resolution, and pull; `bootstrap` when the graph is absent.
- `create_work` for capture, `approve_work` for the human approval gate, `enqueue_work` for lanes, and `execute_work` for an active WorkNode.
- `create_design` for design decisions; `insights` for project learning.
- `discover_data` to find or inspect existing records (work, designs, queue, runs, settings); `settings` to interpret configuration; `query_graph` only as the fallback when no dedicated command answers.
- `patch` for direct document writes; `check` plus `features_and_constraints` for constraints.
- `playbooks` for playbook mechanics, `author_playbooks` to author or change a playbook definition, and `interactions` for pending prompts.

Route graph schema-validation errors to `executable_graph`. Resolve the graph root first, inspect
the current model with `cwpilot patch --schema-paths`, and compare the reported field with the
stored document before repairing it. Use `cwpilot work update` for ordinary supported WorkNode
changes; use an exact JSON Patch `remove` only for a confirmed stale stored field no longer
defined by the current schema. The `--unsafe-allow-extra` flag is a one-call migration escape
hatch only when strict validation blocks that cleanup. Follow the executable_graph skill's
repair steps and rerun the failing graph command to verify the document loads.

## Session-mode boundary

Check the active profile with `cwpilot session show` when it may affect the request. Creative
mode is a control plane for graph state: Work and Design state management, knowledge-document
patches, and explicit queue assignment or state changes that do not start execution. It does not
authorize source edits, starting a run, or advancing a WorkNode or PlaybookRun. This boundary
governs routing across focused skills; a generic permission or example in a focused skill does
not grant creative-mode execution.

In creative mode, do not use:

- `cwpilot queue advance` or `cwpilot queue assign --advance`.
- `cwpilot play create`, `cwpilot play from-node`, `cwpilot play start`, `cwpilot play advance`,
  `cwpilot play facts`, or playbook recovery commands.

Read-only Playbook inspection remains stateless. `cwpilot pull` is status-only and does not
dispatch work. Creative mode does not own or hold an active run merely because it is enabled. If
execution is requested, tell the user creative mode must be cleared before execution can resume;
do not clear it silently.

## Intent routing

Choose one authoritative skill and begin with its first useful read or action. For stale, idle,
or requeue questions, inspect the relevant work/queue/run state once, then continue through the
owning skill instead of repeating status searches.

| User intent | Skill | First appropriate action |
| --- | --- | --- |
| Find ready or blocked WorkNodes | `discover_data` | Read `cwpilot work list`; use `cwpilot work search <terms...>` for a text search |
| Explain one WorkNode | `discover_data` | Read `cwpilot work explain <id>` |
| Inspect project settings | `discover_data`, then `settings` to interpret | `cwpilot settings` |
| Create or capture discussed work | `create_work` | Search existing WorkNodes and designs once, then capture only the authorized scope |
| Approve captured work, when required | `approve_work` | Check the approval setting, then render `cwpilot show-approval work <id>`; never self-approve |
| Assign approved work | `enqueue_work` | Read `cwpilot queue list` once, then assign it without `--advance` |
| Requeue eligible pending entries | `enqueue_work` | Read `cwpilot queue list` once, then use `cwpilot queue requeue` only when the user requested its all-eligible-entry sweep |
| Move one queued item | `enqueue_work` | Read `cwpilot queue list` once, then move the selected entry with `cwpilot queue move` |
| Find a stale or ownerless run | `discover_data`, then `execute_work` | Read `cwpilot queue list` once; inspect a known candidate with `cwpilot play liveness <run_id>` |
| Explain an idle implementer | `execute_work` | Read `cwpilot play show <run_id> --step` and explain its current step or queue state |
| Implement approved work | `execute_work` | Resolve one explicit or unambiguous approved-ready WorkNode, check approval and target, inspect the queue once, then start one run |
| Patch a knowledge document | `patch` | Inspect the target document schema with `cwpilot patch --schema-paths <model>` when needed |
| Change or inspect creative/playbook mode | `session` | `cwpilot session show` |
| Work on designs, insights, constraints, playbook definitions, or pending interactions | Their focused skill | Read the corresponding object or live CLI help once before acting |

`cwpilot queue requeue` has no WorkNode argument: it sweeps every eligible pending subagent-mode
entry into a better-fitting lane. Do not use that sweep to move one named item; inspect its lane
and move only its selected entry with `cwpilot queue move`.

When the user explicitly asks to implement a WorkNode, follow the explicit implementation
routing below after resolving the item and checking approval and target.
In creative mode, do not start the run: tell the user to clear the mode with `cwpilot session clear`
and wait for an explicit retry. An explicit request to create work authorizes capture only, not
approval, assignment, or execution.

Use `implement_work_verify` for a WorkNode run's Verify-step constraint checks. The
configured action is `cwpilot play action <run_id> verify constraint_check`.

## Search existing records

When the user wants to find existing work or design records, load `discover_data`: it has the
search commands, query syntax, and result caps in one place.

Route follow-up work on a found WorkNode through `implement_work_understand`; route design
decisions through `create_design`.

```bash
cwpilot pull
```

For scoped repository-change requests, capture follows `/settings/enable_works_approval`:
when enabled, capture sufficiently specified requests immediately and wait at the approval
card; when disabled, present inferred scope for review before capture. Explicit requests to
create or capture work authorize capture in either setting. New scope or findings amend the
existing WorkNode with `cwpilot work update`; they do not create duplicate work items.

## Explicit implementation requests

Resolve a named WorkNode with `cwpilot work explain <id>` or one unambiguous candidate with
`cwpilot work search <terms...>`. Check approval and target, then read `cwpilot queue list` once.
For unqueued work, choose a fresh unused lane tied to the work (for example,
`implement_<work-alias>`). Preserve a mode the user explicitly chose. Otherwise, choose inline
at `understand_auto` when context is already available, the work is trivial, or it is a
docs/skills change; for other work, choose based on handoff cost and speed. A fresh non-inline
lane starts in auto, so do not move a WorkNode to an inline lane just to select inline. Run
`cwpilot queue assign <id> --lane <lane> --advance` to create a missing lane and start the work
immediately, subject to approval and capacity gates. Do not put this explicit request behind an
occupied lane.

If work is already queued but pending in another lane, move its entry to the selected destination
lane with `cwpilot queue move --from <old-lane> --to <lane> --items <entry-id>`, then run
`cwpilot queue advance --lane <lane>`. Continue an already active run instead of assigning it
again. A fresh non-inline lane starts in `auto`; choose `execution_mode` at `understand_auto`, and
pass `--mode` only when it matches the lane. In creative mode, do not start or advance work; ask
the user to clear creative mode. If approval is missing, render its approval card and wait. If
several candidates match, ask which one.
