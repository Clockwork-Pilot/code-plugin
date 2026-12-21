---
name: check
description: Run standalone feature constraint checks; WorkNode checks run through the Verify action.
---

Load for standalone constraint work or when running `cwpilot check`; also read
features_and_constraints for its full procedure. For checks configured on an assigned
WorkNode, use its Verify step's declared `constraint_check` action instead of running the
project check separately. The action runs automatically when the run has configured checks;
rerun it with `cwpilot play action <run_id> verify constraint_check`. If the action is not
configured for that Verify step, skip it.
A constraint is verified only after it has failed once and passed once; unverified constraints block source edits.
```bash
cwpilot check
cwpilot play create --playbook add_verified_constraint \
  --param feature_id=my_feature --param constraint_id=my_constraint \
  --param behavior="Describe the behavior the constraint must guard"
```
For a WorkNode-scoped check, let Verify run its configured action, or rerun it with
`cwpilot play action <run_id> verify constraint_check`.
When a Stop hook, `pull` step or skill calls for a check, run it immediately (in the background if
long) and report the result — never ask the user whether to run it.
Read `features_and_constraints` for the full constraint lifecycle and dev loop.
