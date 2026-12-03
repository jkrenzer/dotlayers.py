# Agent scripts

Small helper scripts for agent workflows live in this directory.

| Script | Purpose |
| --- | --- |
| [`inbox_nudge.py`](./inbox_nudge.py) | Watches an Agent Mail inbox and alerts an agent when new delivery events arrive. |

## `inbox_nudge.py`

The watcher polls the durable inbox event stream exposed by the `am` CLI. By
default, it prints a terminal bell and a short notice for each new event. For
agent runners or notification services, `--notify-command` runs a command for
each event and sends the event JSON to that command's standard input.

```sh
python .agents/scripts/inbox_nudge.py --project /path/to/project --agent AgentName --watch and agent can also be supplied with `AGENT_MAIL_PROJECT` and
`AGENT_MAIL_AGENT` (or `AGENT_NAME`) environment variables. The watcher saves
its delivery cursor in the user's cache directory and resumes from it on the
next run. Use `--cursor-file` to choose another location, or `--after CURSOR`
to explicitly choose the starting delivery cursor. A new cursor file starts at
the current inbox tail, so only mail arriving after startup triggers a nudge.

Set `--poll-interval` to change the default two-second polling interval. For
example, a custom notifier can consume each event from standard input:

```sh
python .agents/scripts/inbox_nudge.py \
  --project /path/to/project \
  --agent AgentName \
  --notify-command /path/to/agent-notifier
```

By default the script runs as a one-shot wait: it returns **immediately** when
mail arrives, or after `--wait-timeout SECONDS` (default 30) with no mail. Add
`--watch` for continuous watching instead. The one-shot wait uses and updates
the same cursor file, so a later invocation resumes after the last delivery:

```sh
python .agents/scripts/inbox_nudge.py \
  --project /path/to/project \
  --agent AgentName \
  --wait-timeout 60
```

On delivery it prints each event as one JSON line (subject, sender, message
id, cursor) followed by a final status line; on timeout it prints only the
status line:

```text
inbox_status=delivered agent=AgentName cursor=33 count=2
inbox_status=timeout agent=AgentName cursor=33
```

Set the cursor reliably at session start with `--init`, which saves the
cursor, prints `inbox_status=initialized ...`, and exits. It uses `--after
CURSOR` if given (so mail after that cursor is returned by the next wait),
otherwise the current inbox tail. `--after` also overwrites the saved cursor
for a normal wait.

```sh
python .agents/scripts/inbox_nudge.py --project /path/to/project --agent AgentName --init --after 0
```

In one-shot mode the exit statuses are **0** for a delivery, **3** for timeout,
and **1** for an inbox, notifier, or cursor error. Invalid command-line
arguments use argparse's status **2**. A zero-second timeout checks once before
returning timeout.
