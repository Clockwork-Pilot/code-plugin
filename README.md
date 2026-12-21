# CWPilot

CWPilot is a BYOA planning, execution and agent management platform targeted at helping the user utilize coding agents effectively. understand a project and carry work through to completion.

## Supported platforms

The plugin and CLI support Linux (x86_64) and macOS. Windows is not currently supported.

## Install the plugin

### Claude Code

```bash
claude plugin marketplace add Clockwork-Pilot/code-plugin
```

### Codex

```bash
codex plugin marketplace add Clockwork-Pilot/code-plugin
```

## Install the CLI

The plugin's skills and hooks use the `cwpilot` command. Install it with:

```bash
curl -fsSL install.clockwork-pilot.com | sh
```

## Install the GUI app

[![Download the GUI app](https://docs.appimage.org/_images/download-appimage-banner.svg)](https://github.com/Clockwork-Pilot/gui-release/releases/latest)

Choose the download for your platform from the [GUI releases](https://github.com/Clockwork-Pilot/gui-release/releases).

## What Clockwork-Pilot does

Clockwork-Pilot gives coding agents a structured way to understand a project and carry work through to completion. Its skills help agents define features and constraints, capture and organize work, plan repeatable workflows, record project knowledge and design decisions, and review and verify results.

Startup hooks provide project and session context, check setup, and steer the agent toward the appropriate next action. Stop hooks run configured checks and can ask the agent to continue when requirements have not been met.

## Documentation

- [Development guide](docs/DEVELOPMENT.md) — source layout, local workflow, hook architecture,
  and release/build details.
- [`cli_stubs/README.md`](cli_stubs/README.md) — reference implementations of each hook
  event contract.
- [`contract/README.md`](contract/README.md) — provider datasets, Make targets, and
  coverage settings.
