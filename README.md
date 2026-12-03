# Dotlayers

Compose a project's `AGENTS.md` and `.agents/` from an ordered catalog of
template subtrees. The package includes a base catalog and an optional
project-orientation skill.

For a worked example and troubleshooting, see the [overlay guide](doc/overlays.md).
To find entries across catalogs, see the [search guide](doc/search.md).

## Define a catalog

Put `compose.yaml` at the top of each subtree. An entry can reference
sibling subtrees using paths relative to its manifest.

```text
catalog/
├── base/
│   ├── compose.yaml
│   ├── AGENTS.md.j2
│   └── AGENTS.md.yaml
└── team/
    ├── compose.yaml
    ├── AGENTS.md.yaml
    └── .agents/
        └── rules/
            └── review.md
```

In `base/compose.yaml`, put the team subtree after the base.

```yaml
schema:
  version: 1
  kind: schema.krenzer.space/dotlayers/compose/v1
name: Base guidance
id: base
overlays:
  - ../team
```

The loader defaults `schema.kind` to the value shown above and rejects other kinds.

In `team/compose.yaml`, use the same `schema` block, add `name: Coworking Team`
and `id: coworking`, and omit `overlays`. Each manifest needs a nonblank name
and ID. The ID identifies a layer in diagnostics. Select layers by path.
An omitted `uuid` gets a new UUID4 each time the manifest is loaded. Save an
explicit UUID4 to keep its identity stable. Optional tags accept a plain
string or a one-key mapping such as `communication: mail`. A subtree's own
files apply first, followed by each overlay and its subtrees in list order.
References stay within the source catalog.

Files with a final `.j2` or `.jinja2` extension and a preceding output
extension are Jinja2 templates. For example, `AGENTS.md.j2` renders to
`AGENTS.md`. Its context comes from `AGENTS.md.yaml` at the same relative
path in each selected subtree. The context may also use `.yml`. Pick one
extension per subtree and destination.

The composer merges mappings recursively. A later scalar, list, or null
replaces the earlier value. To add and remove sections independently,
use a mapping keyed by section ID and have the template skip null
values.

```jinja
{% for section in sections.values() if section is not none %}
## {{ section.title }}

{{ section.body }}
{% endfor %}
```

A team overlay can suppress an inherited section by setting its key
to null and can add others by introducing new keys.

```yaml
sections:
  legacy: null
  review:
    title: Review
    body: Run the test suite before submitting changes.
```

A later template replaces the earlier template at the same destination.
All selected layers still contribute context. Plain payload files are
copied byte for byte, including YAML under `.agents/` without a matching
template. To generate `settings.prod.yaml`, name the template
`settings.prod.yaml.j2` and its context `settings.prod.yaml.yaml`.

## Scaffold a manifest

```sh
dotlayers scaffold catalog/team --name "Coworking Team" --id coworking
```

Scaffold saves a UUID4 when it creates a manifest and fills missing schema
and identity fields in an existing one. Existing valid values take
precedence over command-line defaults. A complete manifest stays unchanged.

## Requirements and conflicts

Use an ID, UUID, or tag to declare another layer that a composition requires
or conflicts with. An unscoped tag such as `communication` matches that name
and scoped tags such as `communication: mail` and `communication: teams`.
An unmet requirement or matched conflict blocks composition by default.
Use `--manual-requirements` or `--manual-conflicts` to handle the corresponding
issues yourself. The CLI lists them with any descriptions at the end.
See the [overlay guide](doc/overlays.md#require-other-layers).

## Compose a project

For a walkthrough using an existing overlay catalog, see the
[catalog setup guide](doc/catalog_setup.md).

Install the wheel from [GitHub Releases](https://github.com/jkrenzer/dotlayers.py/releases)
with Python 3.14, or install from this checkout with `poetry install`.
Run these commands against an existing project directory. Use
`poetry run dotlayers` from this checkout if its virtual environment is
inactive.

```sh
dotlayers plan /path/to/project
dotlayers apply /path/to/project
dotlayers check /path/to/project
```

The default entry selects the packaged base. Pass `--entry modules/skills`
to add the project-orientation skill. For a local catalog, pass
`--source-root /path/to/catalog --entry base`.
Repeat `--entry` to compose several entries in command-line order. Use
the same ordered list for plan, apply, and check.

Plan previews changes. Apply creates missing files and updates or removes
previously generated files when their contents still match the last
installation. It keeps existing differing files and reports a conflict.
Check returns status 1 for conflicts, pending changes, or structure
diagnostics such as broken local Markdown links or a miscased `SKILL.md`. A
matching check and a successful plan or apply return status 0. Configuration
and operational errors, unmet requirements, and declared conflicts return
status 2.

If a project already has its own `AGENTS.md`, preview and apply with
`--adopt-agents-md` to add a managed section while preserving existing
content. Future applies can update the section without the flag.
A successful repeat makes no file changes. Keep the ownership record
under `.agents/` with the project. If an apply is interrupted, rerun the
command so it can recover the pending operation and reconcile the rest.

## Render desired files in Python

With the package installed on Python 3.14, pass a catalog directory and
entry to the renderer. The result maps relative paths to file bytes.

```python
from pathlib import Path

from dotlayers.composition_render import render_composition

desired = render_composition(Path("catalog"), Path("base"))
```
