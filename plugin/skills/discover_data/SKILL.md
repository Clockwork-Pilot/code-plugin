---
name: discover_data
description: Find and inspect existing WorkNodes, designs, queue entries, runs, and settings with the purpose-built read-only commands; query-graph is only the fallback.
---

Load when the user, or another skill, needs to find or inspect existing records before acting:
"is there work for X", "what is queued", "what does this setting do", "why is this run idle".
Everything here is read-only. Read once, then continue in the skill that owns the action.

## Which command

Use the first row that answers the question. Reach for `query_graph` only when no row does.

| I need to | Run | Use it when |
| --- | --- | --- |
| List WorkNodes, or see which are ready or blocked | `cwpilot work list` | The user asks for status or what is next |
| Find work by topic | `cwpilot work search <terms...>` | You know a keyword, not an id |
| Explain one WorkNode | `cwpilot work explain <id>` | You have an id, or read a search hit before relying on it |
| Find design decisions | `cwpilot design search <terms...>` | Before capturing work or drafting a decision |
| See lanes and queued entries | `cwpilot queue list` | Before assigning, moving, or advancing; read it once |
| See a run's current step | `cwpilot play show <run_id> --step` | Explaining what a run is doing or waiting on |
| Check whether a run is alive | `cwpilot play liveness <run_id>` | A run looks stale or ownerless |
| List available playbooks | `cwpilot play playbooks` | Choosing or explaining a playbook |
| Read project settings | `cwpilot settings` | Explaining current behavior; `--desc` lists every field |
| Check the session mode | `cwpilot session show` | Creative or playbook mode may restrict an action |

To interpret a setting, load `settings`. For pending prompts load `interactions`, for insights
load `insights`. Those skills own their own read commands.

## Searching

```bash
cwpilot work search alpha beta            # alpha AND beta: both words must appear
cwpilot work search "alpha | beta"        # alpha OR beta: either alternative matches
cwpilot design search "alpha beta | gamma" # (alpha AND beta) OR gamma
cwpilot design search 'a\|b'              # the literal text a|b
```

- **AND and OR are concepts, not operators.** Do not type the words `AND` or `OR`: they are
  searched as ordinary words. Whitespace-separated terms in one group are ANDed, and `|`
  separates OR groups. `alpha beta` needs both terms; `alpha|beta` matches either one.
  Matching is a case-insensitive substring test, so a term also matches inside longer words.
- **Arguments** are joined with single spaces into one query before parsing, so
  `search alpha beta` and `search "alpha beta"` are the same query. Quote the query when it
  contains `|` (the shell treats a bare `|` as a pipe) or other shell-special characters.
  Write `\|` for a literal pipe inside a term, and quote it too. An empty group, such as
  a leading, trailing or doubled `|`, is rejected.
- Put related alternatives in one query rather than running several searches.
- Work search covers labels, descriptions, goals, selected target-spec fields, selected evidence
  fields, and qualifying ID matches. Design search covers labels, descriptions, and qualifying IDs.
- `--doc <path>` selects the ExecutableGraph document. Appending `in plugin` searches text files
  under the checkout's `plugin` directory instead of graph records.
- Output is capped at 50 rendered lines. When more lines match, up to 49 are shown followed by a
  notice with the omitted count; at or below the cap there is no notice. Narrow the query
  instead of paging.

A search hit is only a candidate. Read it with `cwpilot work explain <id>` (or open the design)
before reusing, citing, or building on it. Absence of a hit is not proof that nothing exists:
try one broader query with OR alternatives before concluding a record is new.

## Fallback: query-graph

When none of the commands above answers the question, discover what the graph can be asked:

```bash
cwpilot query-graph --methods          # one line per method and what it describes
cwpilot query-graph <method> --help    # that method's params, scope root, and an example
```

Load `query_graph` for the details. Prefer a dedicated command whenever one exists; it is
cheaper, stable, and phrased for the question.

## Then act

Route follow-up work on a found WorkNode through `implement_work_understand`, new scope through
`create_work`, and design decisions through `create_design`.
