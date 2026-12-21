---
name: create_work
description: Capture scoped repository work using approval settings, and author concrete WorkNodes with paths and verifiable goals.
---

Load for scoped repository-change requests when `enable_works_approval` determines capture timing, or when the user explicitly asks to capture/create work.

## Design vs. Work

**DESIGN = knowledge/why** — an architectural decision, pattern, or principle.
**WORK = execution/how** — an implementation task.

- ✅ Design: "Sub-agents spawn fresh with zero context to enforce isolation"
- ✅ Work: "Add `--approve`/`--decline` flags to interactions drain CLI"
- ❌ Design that is really work: "Add `--approve` flag to drain CLI"
- ❌ Work that is really design: "Preserve user agency by gating queue decisions"

The prose/user-story description of a feature belongs on the **WorkNode**'s `--description`,
never in a design bullet.

When a general, reusable rule or principle emerges while scoping or doing a task, capture
that rule as a **Design**; do not encode it as a goal on the task-specific WorkNode. Keep
WorkNode goals focused on concrete, verifiable implementation outcomes. If the rule guides
the implementation, reference its promoted Design with `--design`. The implementation of
that rule, when needed, is separate Work and should point to the governing Design.

## Before capture: one bounded discovery pass

Search once in each relevant source: related WorkNodes, designs, and typed MindMap knowledge.
Use a focused query based on the proposed outcome; inspect only plausible matches and stop
when they do not reveal useful context. Broaden a query only when a result suggests specific
terms to follow. Empty results are normal. Search syntax and result caps are in
`discover_data`.

If a matching WorkNode already represents the requested outcome, inspect it and update or
continue that item instead of creating a duplicate.

If the requested destination is a graph other than the session's project graph, resolve its
document path and pass that same `--doc <path>` to every discovery command and to `work create`
or `work update`. Otherwise, omit `--doc` throughout and use the project default. Do not
discover in one graph and create or update in another.

**Verify the graph that actually received a new WorkNode.** `cwpilot work create` reports
`Command executed on graph at path=...`; compare that returned document path with the intended
ExecutableGraph path. The current directory, the `--doc` argument you intended to use, and
`CWPILOT_PROJECT_ROOT` are not proof that the write went to the requested graph. If the returned
path is wrong, do not present the WorkNode as captured in the requested project or proceed to
approval/assignment. Recreate it with `--doc <intended-graph-path>`, verify the returned path
and inspect it with `work explain --doc <intended-graph-path>`, then remove the mistaken item
from the graph named by the original returned path using `work delete --doc <wrong-graph-path>`.
Keep the requested constraint-check selection and all other scope when recapturing.

For example, the discovery commands are:

```bash
cwpilot work search [--doc <path>] <focused terms...>
cwpilot design search [--doc <path>] <focused terms...>
cwpilot mindmap search [--doc <path>] --query "<work purpose>" --limit 8
```

Read matching WorkNodes and designs before reusing or citing them. Treat design matches as
candidates, and pass `--design <returned-id>` only for decisions that actually govern this
work. A search hit alone is not a reason to attach a design or change the requested scope.

Classify each relevant design before capture:

- **Governing:** the design contains a rule that guides or constrains implementation of the
  requested outcome. Pass its returned id with `--design`.
- **Conflicting:** name the design and identify the specific rule that cannot coexist with the
  requested outcome; explain the incompatibility in the proposal. A shared topic, insight link,
  vocabulary, or inferred relationship is not evidence of conflict by itself. Do not attach a
  conflicting design with `--design` unless it also independently governs the work.
- **Unrelated:** the design shares context or terminology but neither governs nor opposes the
  requested outcome. Do not attach it or report a conflict.

Only report a conflict when an identified design rule directly opposes the requested outcome.
Describe the rule and the incompatible outcome explicitly; do not infer contradiction from
shared insight overlap alone.

For MindMap matches, inspect node properties and connected relationships; use only knowledge
that applies to the proposed work. Add `--domain <domain>` when the relevant knowledge domain
is known. MindMap search is distinct from `cwpilot insight search`, which searches legacy
Insight records. Do not use legacy Insight search as a substitute for MindMap retrieval.

Work capture may also print governing fact/design IDs found through relevant insights as
`candidate ... not linked`. These are suggestions only. Persist a selected candidate in the
WorkNode's `aligned_facts` by explicitly passing `--ground-fact <FACT_ID>` to `work create`
(repeat the flag for multiple IDs). Without that flag, capture creates no grounding refs.
This by-ID `grounds` reference is separate from a reasoned `/mindmap_links` edge and does not
enforce the referenced fact; use the feature-constraint check settings to execute constraints.

For an existing insight that guides the implementation, link insight → work with `informs`:

```bash
cwpilot insight link <domain>:<insight-id> path:<work-json-pointer> informs \
  --reasoning "This decision guides the work's implementation."
```

Feature and constraint links use endpoints in a Spec registered by ID in `project.k.json`.
The typed edge lives in the ExecutableGraph's `/mindmap_links` and refers to the Spec node;
it does not add a reverse link in the Spec or run its checks. Search only identifies
candidates: the agent must choose the endpoints, direction, type, and reasoning.

```bash
cwpilot insight link executable_graph.k.json architecture:insight_api path:/specs/plugin/features/api_feature informs --reasoning "This finding explains why the API feature is required."
cwpilot insight link executable_graph.k.json architecture:insight_api path:/specs/plugin/features/api_feature/constraints/api_contract supports --reasoning "This finding supports the API contract check."
cwpilot insight link executable_graph.k.json path:/specs/plugin/features/api_feature/constraints/api_contract path:/specs/plugin/features/api_feature governs --reasoning "This check governs the feature's required behavior."
```

Supported Spec directions are insight → Feature/constraint (`informs` or `supports`) and
constraint → Feature (`governs`). These links describe rationale or governance. They do not
select a Feature for WorkNode verification; use the WorkNode's explicit
`feature_constraint_checks` gate or `cwpilot check` to run checks.

For a promoted design that actually governs the work, pass `--design <design-id>` when
creating the WorkNode. This writes the work-specific `related_designs` snapshot, which is
shown in approval/work details and read by design-aware work logic. It identifies the selected
design as implementation context; it does not mechanically enforce every design rule. The
generic typed relationship is separate: `insight link ... design-path work-path governs
--reasoning ...` writes a
reasoned edge to `/mindmap_links` for graph traversal; it does not populate `related_designs`
or select the design for the work. Use `--design` for the work's explicit governing-design
selection. Add the generic edge only when that relationship should also be in the shared
graph; they are not a mandatory pair. Use either only after judging the relationship, and do
not attach every search result.

**The rule — work is scoped, then authored.** Do not expand a request into unrelated work
items. For a sufficiently scoped repository change, follow the approval setting below to
decide whether to capture now or present inferred scope for review first.

## Content limits: 200-char cap on --description and --goal values

Both `--description` and `--goal` values are capped at **200 characters** (soft limit with hard cap at 220 chars). If you have a longer description, split it:
- Use `--description` for a short summary (≤200 chars)
- Move additional context into multiple `--goal` entries instead

**Example: splitting an oversized description**

Instead of cramming everything into one long --description:
```bash
# ❌ This fails — description exceeds 200 chars
cwpilot work create "fix_timeout_edge_case" --op edit --path client.py \
  --description "Handle timeout when requests exceed 30s during network degradation with exponential backoff retry logic and detailed error reporting including request id and duration metrics so operators can debug production issues"
```

Split it into a short description plus multiple goals:
```bash
# ✅ Correct — description is short, details go in --goal entries
cwpilot work create "fix_timeout_edge_case" --op edit --path client.py \
  --description "Handle timeout when requests exceed 30s during network degradation" \
  --goal "timeout.backoff=Implement exponential backoff retry logic (max 3 retries)" \
  --goal "timeout.logging=Log request id, duration, and error details for debugging" \
  --goal "timeout.metrics=Emit metrics so operators can detect degradation patterns"
```

## Work lifecycle

**Capture** → **Approve** → **Assign** → **Execute** → **Verify** → **Commit** → **Complete**

1. **Capture** — work item is proposed with operation, path, and goals
```bash
cwpilot work create "scope_work" --op edit --path path/to/file --goal "feature.flag=Description"
```

Choose a specific primary `--path`, list all known additional source files, state the outcome and why in `--description`, include the structural spec, and write goals whose results can be verified. Capturing a WorkNode records the proposal; assignment approval is a separate gate.

For a scoped repository-change request, read `/settings/enable_works_approval/value` and
apply its capture timing. An outcome request does not need the user to repeat the verb
"capture" when approvals are enabled; the approval card remains the human execution gate.

Before proposing feature or refactoring work, inspect `/settings/contract_driven_development/value`
using `cwpilot settings --desc`. When enabled, follow the `implementation-contracts` skill's
guidance when authoring the proposal. Use its criteria to decide whether a contract belongs
in the work, and express that scope through the ordinary WorkNode description, target, goals,
and source files. Do not ask for a separate implementation approach, add a per-work field, or
add a CLI option. Implementation guidance reads the same global setting and loads the skill
when enabled. When the setting is off, load the skill only when the user explicitly requests
contract-driven work.

- **Approvals enabled** (`enable_works_approval=true`) — capture every sufficiently scoped
  requested WorkNode immediately, including user-requested changes and system-generated
  repair work. Do not ask a pre-capture question. After capture, render `show-approval` and
  wait for the user to approve or decline before assignment or execution. The approval card
  is the gate, not a second capture question.
- **Approvals disabled** (`enable_works_approval=false`) — for a repository-change request
  that asks for an outcome without explicitly asking to create/capture work, show the
  complete inferred proposal and wait for the user's confirmation before running
  `work create`. A direct, explicit request to "create work" or "capture this" authorizes
  capture because the request itself is the user's confirmation; do not add a duplicate
  question.

Verify both branches: with approvals enabled, explicit and system-generated scoped work
produce an immediate `cwpilot work create` followed by a rendered `show-approval` card;
with approvals disabled, inferred work stops at a confirmation question before any
`work create` call.

When approvals are disabled, present the inferred scope and criteria for any outcome request
to the user for review before creating the WorkNode. Do not silently turn a requested outcome
into proposed work. The user's review authorizes capture; the resulting proposed WorkNode does
not need a second approval gate before assignment.

An explicit request to create or capture work authorizes capture regardless of the
setting. Approval, when enabled, is still required before assignment or execution.

### Constraint checks are an acceptance gate

When a user asks for full project constraints checks as part of a WorkNode, treat that as a
request to enable the full constraint-check gate. Use bare `--feature-constraint-checks`:

```bash
cwpilot work create "verify project constraints" --op edit --path path/to/file \
  --feature-constraint-checks \
  --goal "scope.change=Describe the verifiable outcome"
```

The bare option selects every configured project spec, feature, and constraint for the
WorkNode Verify action and stores that selection in `target.feature_constraint_checks`.
Do not encode “all constraints” only as a prose goal or use `target.spec` for this selection.
Use `--feature-constraint-checks <JSON>` only when the user asks for a narrower explicit
selection. For standalone checks not tied to a WorkNode, use `cwpilot check`.

When updating an existing WorkNode, use the same field rather than placing check selection
under `--spec`:

```bash
cwpilot work update <work_id> --op edit \
  --feature-constraint-checks '{"spec.k.json":{"contract_implementations":null}}'
```

The JSON is a spec-path-to-feature selector tree; a feature set to `null` selects all its
constraints. Check `cwpilot work update --help-full` for the current interface. The referenced
spec must be reachable through the project index at the graph root. If that root lacks a
`project.k.json`, create one with `cwpilot patch --create-document --model-type Project` and
reference the existing spec there; do not put check configuration in `target.spec`.

Before approval or assignment, inspect the WorkNode with `cwpilot show-approval work <id>`
and `cwpilot work explain <id>`; confirm that a full-check request produced the complete
`target.feature_constraint_checks` selection and that Verify will run it.

## Write it for a dumb agent with zero memory of this conversation

A WorkNode is what survives when this session's context is gone. Whoever executes it later —
a fresh sub-agent, a different session, you after a `/clear` — gets ONLY what is written on
the node. If the investigation that justified the work happened in conversation and isn't
captured here, it is lost. Write every goal as if briefing someone who was not in the room:

- Name exact file paths and line numbers/anchors ("around line N", "next to `<existing
  function name>`"), not "the relevant file".
- Name exact function/variable/key names to reuse or match ("mirror `<helper>` in
  `<file>`", "key format from `<module.function>`"), not "the existing mechanism".
- Spell out literal values, formats, and thresholds involved, not "seed the value
  appropriately".
- State each expected outcome as a concrete, checkable assertion ("command X must print
  Y" / "field Z must equal W"), not "should work correctly".
- State the decision and its rationale, not just the outcome ("use X because Y", not just
  "do X") — the executor should not have to reconstruct why a choice was made.
- Name every dependency this work assumes: another WorkNode it must follow (`--depends-on`),
  prerequisite state, or a file that must already exist.
- One concept per goal. `--goal` content is capped at 200 chars — if a goal is trying to say
  two things, that's the sign to split it into two dotted keys under the same domain prefix
  rather than compress the prose. A rejected long goal is a decomposition problem, not a
  wording problem.

A WorkNode that only a person who remembers this conversation could execute has already
failed at its one job. The implementer receives ONLY the WorkNode assignment — nothing
else from this conversation. Missing context is a capture failure to fix before approval,
never something the implementer is expected to ask you to clarify.

Assume the executor is a cheap, low-judgment model, not a peer who will fill gaps with
inference. That raises the bar past "no missing context" to "no interpretation required":

- Where the change is a text/code edit, quote the exact current line(s) and the exact
  replacement, not a description of the change — a diff the executor can apply, not a
  summary it has to derive one.
- For a discovered bug, give an exact repro/verify pair as its own goal: a command that
  demonstrates the bug failing BEFORE the fix, and a command with the concrete expected
  output or exit code that must hold true AFTER it — so the executor can confirm it fixed
  the right thing without re-deriving the investigation.
- Name every known source, test, skill, and convention file relevant to the area, and any
  linked historical decision (`design` capture) that bears on it, before requesting
  approval — not left for the executor to rediscover.
- If a related skill, convention file, or docstring governs the area (an existing sibling
  implementation to mirror, a project's own CLAUDE.md), name it and say to read it first,
  rather than restating its contents from memory.

A WorkNode a cheap model could only complete by guessing has failed the same way a
WorkNode missing context has.

## New findings before implementation: amend, don't leave them in chat

If new scope, findings, exact files, decisions, or acceptance criteria emerge after a
WorkNode is captured, update that existing WorkNode in place — conversation context is
never an implementation dependency, per "zero memory" above. Do not create a duplicate
WorkNode for the same outcome, whether the original is pending approval, approved, queued,
or already running.

- Use `cwpilot work update <node_id> --description ... / --goal domain.concept=...` to fold
  the finding into the existing pending WorkNode in place, then re-render its approval card
  (`show-approval`). Do not leave it only in chat, and do not create a second WorkNode for
  the same target.
- This applies whether the node is still pending approval or already approved and not yet
  assigned — amend it in place either way rather than letting the run start under-specified.

Checkable example: a pending WorkNode targeting `foo.py` is missing the exact function
name to modify, discovered later in chat. Run `cwpilot work update <node_id> --goal
"foo.anchor=Modify handle_request in foo.py near the retry loop"`, confirm the new goal
appears in `cwpilot work explain <node_id>`, and confirm `show-approval` re-renders the card
with it included.

## `--spec` is a payload field, not a narrative field

`--spec JSON` (`target.spec`) holds an **operation-specific structured payload**: argv for
`--op run`, a file-contents skeleton for `--op create`, an interface-def or useful-samples
dict — something the executor consumes as data, not prose it reads. It is not an overflow
bucket for investigation writeups.

All narrative context — confirmed bug, root cause, what was verified live, the exact fix
location, repro/verify commands, how it was discovered — goes in `--description` and
repeated `--goal domain.concept=...` entries (one concept per goal; split rather than
compress when a goal would exceed 200 chars), per "Write it for a dumb agent" above. If the
context genuinely needs more structure than goals give it, that is a sign to reconsider
scope, not a reason to reach for `--spec`.

Stuffing long free text into `--spec` also causes real, repeated failures, not just a
misfiled field: `--spec` is passed as a single shell-quoted JSON argument, and long prose is
far more likely to contain an apostrophe (`"_activate's"`, `"/v1/validate's"`, "user's",
contractions) that closes the shell's quoting early and breaks the whole command — often with
a confusing downstream error (e.g. `bash: eval: ... syntax error`) that has nothing to do with
the actual `work create`/`work update` logic. Short, targeted `--goal` values are both the
correct field AND far less likely to contain a quote-breaking apostrophe in the first place.

## Dependencies between works

`--depends-on NAME` (repeatable, at create or via `work update`) declares that this WorkNode
must not run before another named work item completes — use it when this work's goals assume
the other's outcome already exists (e.g. a client-side change that reads a constant a separate
WorkNode is adding). Without it, two works assigned to different lanes execute in parallel with
no ordering between them at all, even when one logically needs the other to land first.

Check the prerequisite's current state before adding the relation. A WorkNode already in
`completed` state has no future gate to provide, so do NOT add it to `depends_on`; completed
work is historical context, not a pending prerequisite. Mention it in the description or use
`--link-work` only when that context is useful. Add `--depends-on` only for an unfinished
WorkNode whose future completion is required.

`--link-work WORK_ID` (repeatable, **create only** — wiring it into `work update` is a known gap,
see the `--link-work` bug tracked separately) records a **non-blocking** relationship: two works
worth reading together, neither gating the other's execution. Use it for related-but-independent
halves of the same change (e.g. a client-side and server-side piece of one protocol) so a reader
finds the sibling without either one blocking the other's assignment.

Completely unrelated work needs neither — assign each to its own lane and they run in parallel
with no coordination required. See `enqueue_work` for what a lane assignment does and
does not guarantee about ordering.
