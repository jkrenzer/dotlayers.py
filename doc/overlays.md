# Write and compose overlays

An overlay adds files, replaces a source file, or supplies YAML values for a
Jinja template. An entry selects the layers for a target project's
`AGENTS.md` and `.agents/`.

- [Write a catalog](#write-a-catalog)
- [Identify and tag layers](#identify-and-tag-layers)
- [Require other layers](#require-other-layers)
- [Declare conflicts](#declare-conflicts)
- [Understand precedence](#understand-precedence)
- [Preview and apply](#preview-and-apply)
- [Avoid common pitfalls](#avoid-common-pitfalls)
- [Compose bundled, HTTP, and Git sources](#compose-bundled-http-and-git-sources)

## Write a catalog

The example has a reusable base, a team overlay, and a selector that combines
them. The team changes one inherited setting, adds a rule, and suppresses a
section of the generated index.

```text
catalog/
├── base/
│   ├── compose.yaml
│   ├── AGENTS.md.j2
│   └── AGENTS.md.yaml
├── team/
│   ├── compose.yaml
│   ├── AGENTS.md.yaml
│   └── .agents/rules/review.md
└── team-project/
    └── compose.yaml
```

### `catalog/base/compose.yaml`

```yaml
schema:
  version: 1
  kind: schema.krenzer.space/dotlayers/compose/v1
name: Base guidance
id: base
```

### `catalog/base/AGENTS.md.j2`

```jinja
# Project instructions

Run `{{ checks.command }}` from {{ checks.location }}.

{% for section in sections.values() if section is not none %}
## {{ section.title }}

{{ section.body }}
{% endfor %}
```

### `catalog/base/AGENTS.md.yaml`

```yaml
checks:
  command: pytest
  location: the repository root
sections:
  setup:
    title: Setup
    body: Install the development dependencies before running checks.
  legacy:
    title: Legacy workflow
    body: Run the legacy smoke test before opening a pull request.
```

### `catalog/team/compose.yaml`

```yaml
schema:
  version: 1
  kind: schema.krenzer.space/dotlayers/compose/v1
name: Coworking Team
id: coworking
uuid: fb1de113-25f3-40e2-8fd6-2354d4cde848
tags:
  - coworking
  - communication: mail
```

### `catalog/team/AGENTS.md.yaml`

```yaml
checks:
  command: poetry run pytest
sections:
  legacy: null
  review:
    title: Review
    body: Follow the [review rules](.agents/rules/review.md).
```

### `catalog/team/.agents/rules/review.md`

```markdown
# Review rules

Include the test results in the pull request.
```

### `catalog/team-project/compose.yaml`

```yaml
schema:
  version: 1
  kind: schema.krenzer.space/dotlayers/compose/v1
name: Coworking project
id: team-project
overlays:
  - ../base
  - ../team
requirements:
  - id: base
    description: Supplies the project instruction template.
  - tag: communication
    description: Supplies the team's mail coordination guidance.
```

Every selected subtree needs a `compose.yaml` with integer `schema.version: 1`.
The loader defaults `schema.kind` to `schema.krenzer.space/dotlayers/compose/v1`
and rejects any other value.
`overlays` is an optional ordered list of sources. Local paths resolve from
the directory containing that manifest. Select a local entry with `--entry`
relative to `--source-root`. The [remote source example](#compose-bundled-http-and-git-sources)
shows how to combine bundled entries, HTTP files, and Git repositories.

Keep payloads at the root as `AGENTS.md` or under `.agents/`. Add
`.j2` or `.jinja2` to a fully named output file to render it. For example,
`.agents/rules/review.md.jinja2` produces `.agents/rules/review.md`.
Use the full output path plus `.yaml` or `.yml` for its context file.
A layer may supply context for a template defined in another layer.
For a generated YAML file, `.agents/settings.yaml.j2` uses context such
as `.agents/settings.yaml.yaml`.

Recognizable client payloads outside the managed layout, such as `CLAUDE.md`,
`.claude/`, and `.github/copilot-instructions.md`, produce a warning. Use
`--strict-payload` with `plan`, `apply`, or `check` to make these omissions
an error in CI.

On POSIX, new output files inherit the executable bits of their winning
source. To set the creation mode explicitly, add a mapping of output paths
to quoted octal permissions in that layer's manifest:

```yaml
file_modes:
  .agents/scripts/check.sh: "0755"
  .agents/private-notes.md: "0600"
```

The mode applies to new files and is subject to the process umask. Existing
output modes are preserved across updates. Special permission bits are
rejected, and Windows uses its normal file creation behavior.

## Identify and tag layers

Create a manifest with a saved UUID4:

```sh
dotlayers scaffold catalog/team --name "Coworking Team" --id coworking
```

Run `dotlayers scaffold catalog/team` on an existing manifest to fill
missing schema fields and persist a UUID4. Pass `--name` or `--id` if
either field is missing. A repeat with nothing to add leaves the file
unchanged. Scaffold merges defaults into missing fields at the root and
within `schema`. Existing values take precedence over supplied defaults.
An invalid existing value produces a warning and an example manifest.

- Give every manifest a nonblank `name` for display and a nonblank `id`
  for reference. Keep IDs distinct across the selected layers. A duplicate
  ID error shows both manifest paths and UUIDs, even for copied manifests
  with the same UUID.
- Save an explicit UUID4 to preserve identity between loads. Omit `uuid`
  to generate one when the model is constructed. Reading a manifest does
  not write that value back. Give a new, distinct layer its own UUID4.
- Use a nonblank string for a simple tag such as `coworking`. Use a
  one-key mapping for a scoped tag such as `communication: mail`. Scope
  and value both need nonblank strings. Omitted `tags` defaults to an empty
  list. In Python both formats use the same `Tag` model. Serialization
  preserves their shape, and `is_scoped` identifies mappings.
- Continue to use paths in `overlays` and `--entry`. In this example,
  `../team` selects the layer identified by `coworking`.

## Require other layers

Use `requirements` when a selected layer needs a capability from another
layer. Each list entry has exactly one selector and may include a
`description` explaining the expected functionality.

```yaml
requirements:
  - id: coworking
    description: Supplies the coworking rules.
  - uuid: fb1de113-25f3-40e2-8fd6-2354d4cde848
  - tag: communication
    description: Provides a way to coordinate by mail.
  - tag: {communication: mail}
```

- **ID or UUID** matches the exact value. Use a saved UUID4 for UUID
  requirements so the identity is stable across loads.
- **Simple tag** matches the same simple tag or the scope of a scoped tag.
  For example, `communication` matches both `{communication: mail}` and
  `{communication: teams}`.
- **Scoped tag** matches the exact scope and value. For example,
  `{communication: mail}` requires that mapping.
- Every requirement must be satisfied by another selected layer. A layer
  can satisfy more than one requirement. Selection order does not affect
  matching, and requirements never select layers on their own.

An unmet requirement blocks the command before it changes the target. The
diagnostic gives the source manifest and selector, followed by the optional
description. If you intend to provide the missing functionality yourself,
pass `--manual-requirements` to `plan`, `apply`, or `check`. The CLI
lists every unmet requirement and its description on stderr at the end.
All other checks still apply. See [template constraint state](template_constraints.md).

## Declare conflicts

Use `conflicts` to flag another selected layer that might introduce
incompatible settings. Each item uses the same UUID, ID, or tag selector
as a requirement and can include an explanatory description.

```yaml
conflicts:
  - tag: {communication: teams}
    description: This layer already sets the team's default channel.
```

A matching conflict blocks the command before changes. Pass
`--manual-conflicts` to proceed and list all matched conflicts and their
descriptions on stderr at the end. Use both manual flags if you intend
to handle both kinds of diagnostic yourself.

## Understand precedence

The composer visits a subtree's own files first, then visits the listed
overlays in order. Each overlay's nested overlays run before the next
sibling. In the example, the order is `team-project`, `base`, then `team`.

| Input | Result |
| --- | --- |
| Multiple plain files at the same destination | The last file wins. |
| Multiple templates for the same destination across layers | The last template wins. Context from all selected layers still merges. |
| Two mappings at the same context key | Merge recursively. Omitted keys and values under an empty mapping are inherited. |
| A list, scalar, null, or a change of value type | The later value replaces the earlier one. Lists replace in full. |
| A key explicitly set to `null` | The key stays in the merged mapping with a null value. The example template skips that value. |

The team overlay inherits `checks.location` and the Setup section, uses
`poetry run pytest` as the command, and renders the Review section in
place of the legacy workflow. Use stable mapping keys for independently
editable sections. Use `[]` to clear an inherited list.

## Preview and apply

Install from the package checkout with Python 3.13 or 3.14 and `poetry install`.
Use the installed `dotlayers` from the directory containing `catalog/`,
or use `poetry run dotlayers` from the checkout with paths to your catalog
and target. The target `project/` must already exist.

```sh
dotlayers plan project --source-root catalog --entry team-project
dotlayers apply project --source-root catalog --entry team-project
dotlayers check project --source-root catalog --entry team-project
```

1. **Plan** reports paths it would create, update, or remove. Review all
   changes and resolve conflicts before applying.
2. **Apply** reconciles the target. A second apply with the same inputs and
   unchanged target reports `No changes.`
3. **Check** reports whether the target matches the selected composition.
   It also reports broken local Markdown paths and miscased `SKILL.md`
   filenames. Use the same source root and entry in all three commands.

Exit status `0` means a successful plan or apply, or a matching check.
Status `1` means a conflict or a check that found changes or structure issues. Status
`2` reports invalid input or an operational error. A successful plan can
list pending changes.

To drop the team layer, preview and apply with `--entry base` and the
same source root. Apply removes the clean generated review rule and
regenerates `AGENTS.md` with the base context.

### Existing project files

- A differing file outside composer ownership is a conflict and blocks
  apply. An identical existing file can be reused and stays unowned.
- Use `--adopt-identical` with `plan` and `apply` to take ownership of
  selected outputs that match an unowned file byte for byte. This adopts
  the whole file, including `AGENTS.md` if it matches. Future applies can
  update or remove clean adopted files. Differing files remain conflicts
  unless the separate managed-region option applies.
- For a project-maintained `AGENTS.md`, add `--adopt-agents-md` to both
  preview and apply to append a managed region while preserving existing
  text. Subsequent updates to that region use the normal commands.
- Change generated content in the catalog. Hand edits inside a managed
  file or region cause a conflict. Keep handwritten project instructions
  outside the adopted region.
- Keep `.agents/.dotlayers-state.json` with the target. Ownership lets
  apply remove clean outputs when they disappear from the selected entry.
  After an interrupted apply, rerun apply with the same inputs so it can
  recover the pending operation.

## Avoid common pitfalls

| Pitfall | What to do |
| --- | --- |
| Overlay reference escapes the catalog | Choose a common source root and use relative paths with forward slashes. |
| Two layers share an ID | Check the paths and UUIDs in the error, then give distinct layers distinct IDs. |
| A cycle or shared subtree is reached twice within one entry | List each layer once in that entry's traversal. Across separate `--entry` selections, a shared layer is reused at its first occurrence. |
| Context file appears in the output or errors as orphaned | Match its relative path to a template's full output filename. Unmatched YAML under `.agents/` is copied as payload. Unmatched root `AGENTS.md.yaml` or `AGENTS.md.yml` is an error. |
| Two candidates compete at the same path | Use one template extension and one context extension per layer and destination. Pick either a plain file or a template for that destination across the whole composition. |
| YAML fails to load | Use one document with a mapping at the root and unique string keys at every mapping level. Quote strings that YAML could read as booleans or numbers. |
| A required Jinja value is missing | Put defaults in the base context or guard optional fields explicitly. Jinja uses strict undefined handling, so a missing value can prevent rendering. |
| A template tries to include or extend another file | Keep the template self-contained. The renderer has no file loader for includes, imports, or inheritance. |
| A destination aliases another path, or a file blocks a directory | Use distinct, portable names. Avoid names that differ only by case, Windows-reserved names, symlinks, and junctions along source and target paths. |
| An overlay tries to install a composer state, lock, or recovery file | Leave the composer metadata in place. Exclude its reserved paths from catalog payloads. |

## Compose bundled, HTTP, and Git sources

A manifest can select entries from multiple sources in the same `overlays`
list. For example, save this as `catalog/project/compose.yaml`:

```yaml
schema:
  version: 1
name: Team project
id: team-project
overlays:
  - builtin:modules/skills
  - "https://example.org/shared/review.md#.agents/rules/review.md"
  - "git+ssh://git@github.com/my-org/private-overlays.git#ref=refs/tags/v1.0&path=team"
```

`builtin:` selects an entry in the installed package. The HTTP URL downloads
a single file. Its fragment is the destination or template source path,
such as `.agents/rules/review.md` or `AGENTS.md.yaml`. Quote URLs in YAML so
their fragments are preserved. For a hosted composition manifest, use its
HTTP(S) URL without a fragment. A hosted manifest lists its payloads
explicitly in `overlays`, for example
`review.md#.agents/rules/review.md`. Relative URLs resolve from the
manifest URL. A relative directory entry resolves to its `compose.yaml`.

Use `git+https://`, `git+ssh://`, or `git+http://` for Git repositories.
`ref` selects a branch, tag, or commit and defaults to `HEAD`. Pin a commit
to reproduce the same composition across runs. `path` selects the subtree
containing `compose.yaml` and defaults to the repository root. Git uses
your configured credential helpers or SSH authentication. The checkout
is temporary and the target remains untouched during preview.

Use the same manifest for all three commands:

```sh
dotlayers plan project --source-root catalog --entry project
dotlayers apply project --source-root catalog --entry project
dotlayers check project --source-root catalog --entry project
```

You can also pass a bundled selector or source URL directly as a repeatable
`--entry` argument. Remote entries follow the same merge order as local
entries.
