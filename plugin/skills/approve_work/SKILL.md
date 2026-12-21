---
name: approve_work
description: Handle the human approval boundary, tokens, decline, and postponement for work.
---

Load when a captured work item is awaiting user approval.

# Approvals

When approval is required, human approval is the boundary between captured and assignable work.
When `enable_works_approval=false`, proposed work does not enter this gate; inferred work still
requires user review before capture.

What approval means:
- Work: "I have reviewed this and authorize it to be assigned"
- Design: "I have reviewed this decision and authorize it to be promoted"
- Never self-approve — approving your own work/design is forbidden

Approval vs. execution:
Approval is separate from execution. Approval authorizes assignment, not implementation. In
creative mode, Work and Design graph-state actions remain available, but queue operations must
not start execution and PlaybookRuns are not started or advanced. Never use `cwpilot queue advance`
or `cwpilot queue assign --advance` in creative mode, and do not clear the profile silently. Tell the user
when execution requires creative mode to be cleared.

Outside creative mode, and only when the user requested execution, an approved work item may be
enqueued automatically when `auto_enqueue` is enabled and `cwpilot queue advance` runs; it starts
only when dispatch selects it and its lane is available. When automatic enqueue is disabled,
assign the work explicitly. When
`only_external_approvals=true`, decisions happen outside the session and approval cards are not
rendered here.

Approval workflow:

# Approve (requires token from show-approval)
```bash
cwpilot work approve <work_id> --token $TOK
cwpilot design approve <design_id> --token $TOK
```

# Decline (removes the item)
```bash
cwpilot work delete <work_id>
cwpilot design delete <draft_id>
```

# Postpone — suppresses approval prompts for a duration such as 1h, 30m, or 2d
```bash
cwpilot work postpone <work_id> 1h
```

Approval applies to the content that was reviewed. A content change can invalidate work approval
or draft-design approval; re-render the card and get a new decision before assignment or promotion.
Unchanged approval is durable.

If scope, findings, or criteria change after capture, update the existing WorkNode in place
and re-render its approval card when it is still pending approval. Do not create a second
WorkNode for the same outcome.

2. **Approve** — when required by `/settings/enable_works_approval`, the human reviews and
   approves or declines before assignment
```bash
# see pending approvals, get token while rendering
cwpilot show-approval work <work_id|alias>
cwpilot work approve <work_id> --token $TOK        # approve with token
```
