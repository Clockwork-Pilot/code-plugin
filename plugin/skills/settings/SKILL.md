---
name: settings
description: Understand ExecutableGraph settings for approvals, queueing, execution, models, and constraint enforcement.
---

Load when interpreting or changing ExecutableGraph settings.

# Settings

Document-level settings live in `/settings` of the ExecutableGraph. Use `cwpilot settings --desc` to inspect the supported fields and their descriptions. Persisted settings may be wrapped as `{ "value": ..., "description": ... }`; the model unwraps these values when loading.

## Approval and work capture

**`contract_driven_development`** (default: `false`)
- When enabled, work proposal and implementation guidance loads the Open Contract skill. Contract work is described using the WorkNode's existing description, target, goals, and source files; no per-work approach is stored.

**`enable_works_approval`** (default: `true`)
- Controls whether a captured WorkNode requires approval before assignment.
- When `false`, work may be assigned without that approval gate.

**`enable_dialogs`** (default: `true`)
- Controls approval presentation only: interactive dialogs versus plain text. It does not enable or disable the approval requirement.

**`only_external_approvals`** (default: `false`)
- When `true`, approval decisions happen outside the session. The session does not render approval cards or block on an approval move; it reports external decisions instead. This takes precedence over `enable_dialogs` for approvals.

## Queueing and concurrency

**`auto_enqueue`** (default: `true`)
- When enabled, `cwpilot queue advance` automatically places eligible ready work into lanes. It controls automatic queueing, not whether the orchestrator may run ready work.

**`max_concurrent_works`** (default: `3`)
- Caps WorkNodes in the `in_progress` state. PlaybookRun count does not determine this cap.

**`max_concurrent_runs`** (legacy fallback)
- If `max_concurrent_works` is absent, the legacy value is used as the WorkNode cap. It does not cap PlaybookRuns; prefer `max_concurrent_works` in current documents.

## Completion and stop behavior

**`auto_commit_on_completion`** (default: `true`)
- When a WorkNode completes with file-change evidence, the system raises the commit interaction automatically. This setting is the standing authorization used by the completion flow to commit verified work; follow the active playbook's commit step and record only evidenced files.

**`hold_stop_on_subagents`** (default: `false`)
- When `true`, the Stop hook blocks while sub-agents are running. When `false`, it allows stopping with sub-agents still running.

## Constraint enforcement

**`enable_constraint_enforcement`** (default: `true`)
- Enables Stop-hook constraint freshness enforcement and automatic repair-work creation. This is the setting that controls enforcement.

`contains_unverified_constraints` is a separate, auto-managed field on Spec documents, not a configurable `/settings` entry. It reflects whether constraints still need verification; see the feature and constraint lifecycle guidance before changing constraints.

## Model selection

**`models`**
- Stores model configuration by agent provider. Each provider entry contains the active model and effort plus an escalation ladder. The model definition supplies provider defaults when a provider has no explicit entry.

When explaining a setting's live value, inspect the current graph's `/settings` rather than assuming the model default is configured. Use the settings CLI for a read-only view when the current session mode permits it.
