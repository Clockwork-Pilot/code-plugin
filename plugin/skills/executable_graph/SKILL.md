---
name: executable_graph
description: Understand the ExecutableGraph document and use cwpilot pull to navigate a graph-driven project.
---

Load when entering a cwpilot project or locating its graph.

# ExecutableGraph — what it is

A cwpilot-driven project keeps one **ExecutableGraph** document named
`executable_graph.k.json` under the resolved project root. It holds the project's decisions
and the work that follows from them, so a session can pick up where the last one stopped.

It is a *document*, not a scratchpad: read it with graph-reading commands and make changes
through `cwpilot patch` transactions, not a text editor. Patches are validated and applied
atomically; a conflicting concurrent update aborts the transaction. The following command
acts as the router when the next action is unknown:

**Important**: No piping cwpilot pull, as its instructions are meaningfull, and any partial
instructions it renders - are useless and will cause incorrect operaton.

```bash
cwpilot pull                       # steer when stopped and the next action is unknown
```

Graph commands resolve the document under `CWPILOT_PROJECT_ROOT`, then use the project root
recorded by the active SessionStart hook. If neither identifies a root, cwpilot refuses to
guess which project to open. Set `CWPILOT_PROJECT_ROOT` or pass `--doc <path>` to a command
that supports it; `--doc` is a command-specific option, not a global option on `cwpilot`.

## Repairing a graph schema error

When a graph command reports an unknown or invalid field, first establish which document it
read. Check `CWPILOT_PROJECT_ROOT` and the SessionStart-recorded root; the current working
directory and a project `.env` file do not select the graph implicitly. If that is not the
intended document, use `--doc <path>` on the failing command when supported.

Inspect the current model before changing stored data:

```bash
cwpilot patch --schema-paths executable_graph.k.json
```

`--schema-paths` accepts either a model name or a document path. Compare the reported field
and JSON Pointer with the current schema, then inspect the corresponding stored value and
identify its owning object. A field present in the current schema is not stale; do not remove
it just because a command failed. Check whether the error instead names a different field,
document, or model version.

For a supported WorkNode field on a valid graph, use `cwpilot work update <node_id>` with the
appropriate option. If the stored document contains a field that the current schema no longer
defines, treat that as stale stored data: remove only the confirmed field at its exact JSON
Pointer with `cwpilot patch`. For example, put the single operation in a patch file and apply
it through the CLI:

```json
[{"op":"remove","path":"/children/example/obsolete_field"}]
```

```bash
cwpilot patch --stdin executable_graph.k.json < patch.json
```

Use `--unsafe-allow-extra` only if strict validation prevents this cleanup patch from loading
the document. It applies to that one patch call; include only the confirmed `remove` operation
and do not use it to add or retain unsupported fields. Then rerun the graph command that
reported the error and a relevant read command, such as `cwpilot work list` or `cwpilot pull`,
to confirm the repaired document loads.

Do not delete a field merely to make validation pass. Confirm that it is absent from the
current model and stale in the stored document first. If the field is still supported, repair
the actual validation problem instead.

## What it holds

- **Work** — a persisted work assignment, includes description, goals and its target
- **Designs** — a decision that was made and the reasoning behind it
- **Insights** — what was learned along the way, kept so a later session can find it
- **Queues** - execution lanes, for works to be assigned and executed sequentially per queue
- **Features and Constraints** — behavioral contracts and their verification status
- **Settings** — document-level configuration

Items reference each other — a work item can depend on another, or trace back to the design
that motivated it.
