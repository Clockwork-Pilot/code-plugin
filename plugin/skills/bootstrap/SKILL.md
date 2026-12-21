---
name: bootstrap
description: Bootstrap a cwpilot project before any graph commands when no graph document exists.
---

Load when the project's `executable_graph.k.json` does not exist.

If the graph document is absent, bootstrap before running graph commands such as `pull`. From the project root, invoke `bootstrap` through the exact absolute cwpilot executable supplied in the active session's SessionStart notice; do not resolve the executable through `PATH`.

With no `--doc` argument, bootstrap uses the same project graph path resolver as other commands. It creates an `ExecutableGraph` document; if one already exists, bootstrap skips it without overwriting it. Bootstrap does not create a Spec document.

```bash
cwpilot bootstrap [--doc <path>]
```
