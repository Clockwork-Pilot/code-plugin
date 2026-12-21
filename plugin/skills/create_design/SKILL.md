---
name: create_design
description: Capture and promote technical designs when work needs architectural, integration, contract, regression-prevention, solution-choice, project-scope, coordination, or corrective reasoning beyond the WorkNode and attached designs.
---

Load when recording a design decision.

## When to capture a design

Consider a separate design when a work item requires technical reasoning or coordination
that is not already captured by the WorkNode and its attached designs. Common cases include:

- **Architecture and contracts:** changing system or component boundaries, responsibilities,
  dependencies, or a contract used by existing consumers. Record the affected boundaries,
  consumers, rationale, compatibility guarantees, and migration needs.
- **Integration and coordination:** coordinating changes across components or independent
  tasks, agents, or sessions. Record component interactions, affected contracts, dependencies,
  shared assumptions, and decisions that must remain consistent.
- **Shared behavior and regression prevention:** changing shared functionality that could
  affect unrelated consumers. Record affected consumers, existing behavior and invariants to
  preserve, and regression scenarios.
- **Technical choices:** selecting among approaches with materially different consequences.
  Record the selected approach, rejected alternatives, rationale, trade-offs, and conditions
  that would justify reconsidering the choice.
- **Project or system scope:** changing or clarifying what belongs inside the project or
  system, its responsibilities, or its boundary interfaces. Record what is included or
  excluded, affected components, and the rationale for those boundaries.
- **Corrections and revisions:** resolving conflict with established architecture or prior
  decisions, addressing failed attempts or regressions, or revising a design when new evidence
  invalidates an assumption. Record the discrepancy or failure cause, unsuccessful approaches,
  revised solution, and measures to prevent recurrence.

Consolidate related concerns into one design when they belong to the same technical solution.
A matching case alone does not require a separate design: skip one when the WorkNode and its
attached designs already provide enough context to guide implementation.

## Search related records first

Before drafting a decision, explore existing designs with `cwpilot design search` and search
related WorkNodes with `cwpilot work search`; see `discover_data` for command syntax and search
behavior. Also search the decision's key terms with
`cwpilot insight search "<decision topic>" --json`. Narrow queries when needed, then inspect
plausible matches before deciding whether the new design is related.

## Design lifecycle

Capture → Approve → Promote → Active

1. Capture — design bullets are drafted under /draft_designs
```bash
cwpilot design create "Feature name" \
  --description "Mechanism or rationale" \
  --promote
```
`--promote` records that the draft is intended for `/designs`; it does not promote it.
2. Approve — a human reviews the draft before promotion. `design create` never approves or
   promotes it; render the approval card to obtain a token.
```bash
cwpilot show-approval next                        # see pending design approvals
cwpilot design approve <draft_id> --token $TOK    # approve for promotion
```
3. Promote — approved design moves to /designs and creates a thin MindMap insight for
   provenance. That generated record is not an agent-judged relationship to other insights.
   Search results and generated references are candidate discovery only. After promotion,
   inspect plausible related records, choose the relationship and direction, and record why
   with `cwpilot insight link` before relying on it. For example, link an insight → design
   with `informs` when the insight influenced the design, or `supports` when it provides
   evidence for the design's claim. A design → work `governs` edge is a generic graph
   relationship. When capturing a WorkNode that the design governs, also select it with
   `--design <design-id>` if the work-specific `related_designs` record is needed; the edge
   does not create that selection. Use canonical `path:/...` endpoints for graph entities
   and required `--reasoning`; skip candidates without a concrete relation.
4. Active — promoted design becomes part of the project's decision record; immutable except description
cwpilot design update <design_id> --description "Updated rationale"
