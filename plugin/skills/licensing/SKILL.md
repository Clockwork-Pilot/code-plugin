---
name: licensing
description: Activate and inspect cwpilot device licenses, seats, and ephemeral runner leases.
---

# Cwpilot licensing

Load when a request concerns license activation, status, validation, seats, renewal, or
runner leases. Use the CLI as the source of truth for available commands and flags.

License keys and returned credentials are secrets. Pass them only to cwpilot commands;
do not copy credential contents into logs, reports, or commits.

## Device license

```sh
cwpilot license activate --key <KEY> --alias "<device label>"
cwpilot license status
cwpilot license validate
cwpilot license renew
cwpilot license seats --key <KEY>
cwpilot license deactivate --key <KEY>
```

`status` inspects cached credentials locally. `validate` asks the configured server to
check the activation, including revocation. `renew` refreshes the host runtime token from
the stable seat token. `seats` lists live machines holding a key. Deactivation releases a
seat; use `--device-id <ID> --key <KEY>` only when the user identifies another machine.

`CWPILOT_LICENSE_SERVER` selects the server; commands that accept `--server` can override
it for that invocation.

## Ephemeral runner leases

```sh
cwpilot license runner status
cwpilot license runner list
cwpilot license runner lease
cwpilot license runner release
```

`status` inspects the cached lease locally. `list` reports active server leases. `lease`
acquires or renews the current container's runner-scoped credential. `release` frees this
container's lease; `release --all --key <KEY>` releases all runner leases for the cached
activation and requires an explicit request for that broader action.
