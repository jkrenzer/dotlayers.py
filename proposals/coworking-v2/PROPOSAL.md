# Coworking v2: proposal notes for dotlayers

Notes for a discussion with dotlayers about the coworking layers in this catalog. They are built and
used in the protonotary.py repository first, then proposed here for discussion. Built on dotlayers
v0.1.0a3.

## Summary

1. **Core plus add-ons.** One short core protocol (`coworking`) and a role guide (`agent-roles`);
   everything heavier is an add-on layer that adds keyed sections and roles. The light recipe is
   core plus roles; the full recipe adds every add-on.
2. **Keyed sections.** Every composed file (protocol, role guide, agents, skills, indexes) is built
   from keyed parts by one generic template, so add-ons insert text without overriding a template.
3. **Roles can be merged and split during work,** by explicit triggers, decided by the coordinator
   within the maintainer's limits, with hard and soft constraints.
4. **Tools first, files as fallback.** Sessions check for messaging and memory tools and use them;
   the board, briefs and hand-offs stay the record. Availability is expressed with soft requirements
   on `communication`, `memory` and `usage-meter`.
5. **Decision discipline.** Only the maintainer's verbatim, dated words decide; everything else is a
   labelled proposal.

## Layers offered upstream

- `coworking` (replaces `coworking`): keyed sections, gitignored state, decision discipline,
  questions file, refusals, scratch isolation, tools-first check.
- `agent-roles` (replaces `agent-roles`): front matter with model, effort and tools; merge and split
  rules; coordinator inline threshold.
- `coworking-lanes` (new): worktree lanes, rebase after a squash merge, regenerated locks,
  `integrator` role.
- `coworking-budget` (replaces the budget toggle): guardrails, pacing, `planner` role, a fallback
  without a usage meter.
- `coworking-checkpoints` (replaces the checkpoints toggle): pause milestones, `PAUSE`/`PAUSED`,
  save points.
- `coworking-defects` (new, next to the research finding form): defect form `F-nn`, gap classes.
- `coworking-claude-code` (complements `client-claude-code`): run modes, messaging, subagents
  refused report files.
- `roles-sweeper` (new): cheap one-shot read-only sweeps.
- `roles-researcher` (new; their cartographer refers to one): research finding form with certainty
  per claim.
- `roles-cartographer` (adapts `agent-roles-cartographer`): templated front matter, condensed.
- `roles-records` (new): keeper of tool-generated records.
- `roles-release` (new): release manager, held by the coordinator by default.
- `roles-interviewer` (new): delegated maintainer conversation.
- `session-start` (extends `session-start`): memory link, context pickup report, tool and guardrail
  check.

`usage-caut` (a usage meter on `caut`) and `skeleton` are offered as examples, not as modules.

## Relation to existing modules

1. **Soft requirements already exist.** Their `coworking` module already declares soft requirements
   on `communication` and `memory` with rendered fallbacks; this catalog keeps them and adds only
   `usage-meter` (for `coworking-budget`). New is the rule that every session also checks the
   session itself for such tools and asks the maintainer before one is added.
2. **Merge and split build on theirs.** Their solo and delegated modes, and "announce an additional
   role, save progress and ask for a split" in `coworking` and `agent-roles`, are the precursors of
   the merge and split rules; v2 adds triggers, the decider, recording and constraints.
3. **`write-brief` clashes with `briefs`.** Their `briefs` module ships a skill of the same name
   with four skeletons. Proposed resolution: one skill upstream, theirs, whose skeletons gain our
   fields (sources in reading order, not in scope yet, usage stop rule, escalation) and point to the
   coworking forms; our `write-brief` is dropped when `briefs` is selected (a conflict declaration
   until then).
4. **Overlap with `durable-decisions`.** Their module keeps decision records and a user decision log
   in tracked files; our register is gitignored, verbatim and session-bound, and durable outcomes
   move into records only with approval. Proposed: keep both, with the register as the intake and
   `durable-decisions` as the durable home; the decision-row form and their log row should share
   columns.
5. **Forms path.** Their forms live in `.agents/references/coworking/`; ours moved to
   `.agents/context/coworking/forms/` because this repository's rules index context by folder and
   the maintainer chose that path. Upstream, keeping their path is fine; the forms' content is what
   matters.
6. **Paths stay configurable.** Their tracked default paths (`WORKBOARD.md`, `work/`) are
   configurable settings; ours default to the gitignored state folder through the `state_dir`
   placeholder. Proposed upstream: keep the settings configurable and change only the defaults to a
   gitignored folder, with the ignore entry shipped.

## Keyed-sections convention

1. **One template.** `skeleton/AGENTS.md.j2` renders `vars`, an optional flat `frontmatter`, and
   `sections` with `order`, `title`, `level`, `text`, `items` (keyed, nested), `numbered` and
   `after`; null removes a section or item. Copies must stay identical because dotlayers has no
   include; `verify.py` checks them.
2. **Provided tags.** A section or item with `if_tag` or `unless_tag` renders only when a
   requirement on that tag matched (from `dotlayers.requirements`), which gives a text and its
   fallback in one file.
3. **Ownership.** A section's `order` and `title` belong to the layer that owns it; others add
   items. Protocol orders: core 50 to 1200, add-ons from 1500 (`coworking/README.md`).
4. **Per-file context.** Placeholders are per output file, so a project layer sets them in every
   file it customises. A global context would remove that repetition.

## Merge and split mechanism

Triggers (workload, context, usage, risk, conflict of interest, new assessment), the decider (the
coordinator, or the agent working alone), recording (a board line; every report names the roles
held), hard constraints (never implementer and reviewer on one change; maintainer authority never
moves; one writer per path; strictest boundary per task), soft constraints lifted with a board note,
transfer and reversal. Integrator, planner and release manager are standing merges of the
coordinator, split off when heavy. Text: `agent-roles/.agents/context/agent-roles.md.yaml`.

## Interviewer role

A role for the maintainer conversation: context, explanations, other roles' questions, collecting
input. The coordinator delegates the maintainer channel for the interview's duration. As a subagent
that cannot ask the user, it prepares the interview (ordered questions, context, defaults, effects)
and the coordinator asks. Answers are recorded verbatim and dated, its own summaries are labelled
interpretation, and it never decides; it proposes register rows.

## Depends on dotlayers

1. **#5 and #7:** file modes of new files and ownership of identical existing files; until then
   `verify.py --write` renders the tree.
2. **#9:** the Claude Code adapter keeps `model`, `effort` and `tools` from role front matter.

## Open points

1. Global template context, or an include, so the template is not copied per file.
2. Whether `if_tag`/`unless_tag` belongs in dotlayers' own templates.
3. Whether the cartographer and researcher stay separate roles upstream.
4. A records keeper generic enough for other tools than protonotary.
5. Front-matter line length: mdformat's front-matter plugin re-dumps long values on one line, so
   descriptions are kept under 100 characters.
