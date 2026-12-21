---
name: execute_work
description: Execute, verify, review, and close out a WorkNode run.
---

Load when a WorkNode is dispatched or an implement_work run is active.

## Work lifecycle

**Capture** → **Approve** → **Assign** → **Execute** → **Verify** → **Commit** → **Complete**

1. **Capture** — work item is proposed with operation, path, and goals
```bash
cwpilot work create "scope_work" --op edit --path path/to/file --goal "feature.flag=Description"
```
2. **Approve** — when `/settings/enable_works_approval` is `true` (the default), a human
   reviews and approves or declines the work before assignment. When it is `false`, there is
   no approval gate; follow `create_work` for capture authorization.
```bash
# see pending approvals, get token while rendering
cwpilot show-approval work <work_id|alias>
cwpilot work approve <work_id|alias> --token $TOK   # approve with token
```
3. **Assign** — with `auto_enqueue=true` (the default), ready work is enqueued automatically;
   inspect the queue before assigning again. With `auto_enqueue=false`, assign it explicitly.
```bash
cwpilot queue assign <workid|alias> --advance    # assign and start if the lane is available
```
4. **Execute** — advancing the queue entry materializes its PlaybookRun. Queue assignment
   with `--advance` starts it when the lane is available; otherwise use `cwpilot queue advance`
   after the lane is free. Do not run `play from-node` as a second start path after queue
   assignment; it creates or reuses a queue entry, and a different binding can create another
   entry. Read the run ID from the queue command's output.
5. **Advance through steps**: understand, implement, verify, review, commit, etc. Follow the
rendered step instruction or:
```bash
cwpilot play advance <run_id> --fact key=val  # perform step, record fact, advance
```

For a bound run, inspect the current step with `cwpilot play show <run_id> --step`, perform its instruction, record actual evidence with `--fact`, and advance once per performed step. Verify the real diff and test output before acceptance; close out the run through review and commit according to its rendered instructions.

### Sub-agent handoff ownership

The sub-agent performs only the dispatched step and returns its execution evidence. It
must never run `cwpilot play advance` or close out the PlaybookRun. After the report
returns, the orchestrator records `agent_finished`, checks the reported files and
evidence, and advances the run itself through verification, review, commit, and
closeout. Treat the sub-agent's report as input for verification, not as acceptance.
