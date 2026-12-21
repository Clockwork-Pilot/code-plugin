---
name: query_graph
description: Fallback for read-only graph questions that no dedicated command (work list, work search, design search, queue list, settings) answers; discovers query-graph methods.
---

Load only as a fallback, after `discover_data` and its dedicated commands (`cwpilot work list`,
`work search`, `work explain`, `design search`, `queue list`, `settings`) did not answer the
question. Prefer them whenever one fits.

### Discovering methods
Query graph supports plenty of predefined query methods:
```bash
cwpilot query-graph --methods                # one line per method + its describe:
cwpilot query-graph <method> --help          # that method's params, scope root, an example
```

Search syntax, result caps, and how to read a hit live in `discover_data`.
