# Records keeper role

The `records-keeper` for tool-generated records (decision, requirement or specification records
rendered by a tool) and the protocol section *Tool-generated records*. Requires `agent-roles`; soft
requirement on `coworking-defects` for filing the tool's defects. The `protonotary` entry does not
use it: its `arch-recorder` is the project's records keeper.

## Placeholders

- `records_dir`, `records_tool`, `records_checks`: the records folder, the tool and its checks.
