---
name: getting-started
description: Finish setting up the plugin by installing its programs, and find the right cwpilot to run. Use right after installing the plugin, or when cwpilot is missing, outdated, or refused.
---

Load right after installing this plugin, or when `cwpilot` is not found, is refused by the
PreToolUse guard, or SessionStart reports a setup problem (missing, incompatible, or failing
verification).

# Getting started

Installing the plugin adds its skills and hooks. Its programs, including the `cwpilot`
command the skills rely on, come from one setup command that the user approves. Everything
below is about running that command once and then knowing which `cwpilot` to run.

## 1. Ask where cwpilot is

Run the plugin setup helper. Its absolute path is in this session's SessionStart context
("Plugin setup helper: `…/cwpilot-path.sh`"):

```bash
<path from SessionStart context>
```

Write the whole path out literally. Do not put it in a shell variable or `$(...)`: the
PreToolUse guard refuses a command it cannot read literally. If the SessionStart context has
no helper path, ask the user to restart the session; do not hunt for the plugin directory.

- It prints one line, the command to type for cwpilot: the shortest path to the binary for the current environment. Setup is done: go to step 3.
- If it fails, stdout is empty and stderr says why and gives the exact setup command to run.
  Go to step 2. The exit code tells the two failures apart:
  - `1`: cwpilot is not installed.
  - `2`: cwpilot is installed but fails its stored signature (or has none).

Do not search for `cwpilot` yourself (`ls`, `which`, `find`, `$PATH`), and do not reuse a path
from memory or an earlier session. Only what the helper prints is valid.

## 2. Run setup, with the user's consent

The setup command downloads and runs a remote script, so ask the user first
(AskUserQuestion on Claude Code; directly in the message on Codex), once per session. Never run it silently and do not ask again after an answer. 
Unless the user requests proceeding with the cwpilot functions, then you can repeat the cycle and ask the user again. 

Run the command exactly as the script's stderr or the SessionStart notice gives it. It
already has the right version in it: do not edit it, add arguments, or write your own.

## 3. Verify and use

Run the helper from step 1 again; it must now print a command. Use exactly that for every
cwpilot command this session: if it printed `cwpilot`, type plain `cwpilot ...`; if it
printed a path, run `<path> ...` instead. If a command is refused, re-run the helper and
use what it prints.

No new session is needed. If the helper still fails after setup, report its stderr and the
setup command's output to the user rather than working around it, propose filing a report on GitHub issues.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Script exit 1, or `cwpilot: not installed` | Step 2. |
| `not compatible with this plugin` | Run the setup command again; it updates to the matching version. Do not run the old one. |
| Script exit 2, or `does not match its stored signature` | Run the setup command again; it re-verifies and repairs. Do not run that cwpilot meanwhile. |
| `found but not executable` | Check the file's execute permission; re-run setup if it persists. |
| SessionStart offers to install a faster hook runner | Optional. Offer it once; the plugin works without it. |

Once cwpilot runs, continue with the `cwpilot` skill;
