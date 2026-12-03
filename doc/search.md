# Search overlay catalogs

Use `dotlayers search` to discover overlays before selecting them for a plan.
Search reads catalog sources without evaluating templates or writing project
files.

```sh
dotlayers search 'tag:mcp AND (readme:"shared mailbox" OR file:".agents/tools/*-mcp.json")'
dotlayers search 'tag:"language:python" AND NOT tag:experimental' --json
dotlayers search --source builtin: --source ./overlays 'readme:"MCP configuration"'
dotlayers search --source 'git+https://example.org/team/overlays.git#ref=v1.2.0' 'tag:mcp'
```

## Query terms

| Term | Matches |
| --- | --- |
| `tag:mcp` | A simple tag, or the scope of a scoped tag. Tag matching follows composition requirements, including case sensitivity. |
| `tag:"language:python"` | A scoped tag with that exact scope and value. |
| `readme:"shared mailbox"` | A case-insensitive substring in the overlay's top-level `README.md`. A bare word or quoted phrase also searches this field. |
| `file:".agents/**/SKILL.md"` | A path contributed by this overlay. Use POSIX globs, with `**` matching across directories. Templates match by output path. |
| `grep:"(?i)streamable[- ]http"` | A regular expression in the overlay's UTF-8 source files, including its manifest, hidden files, and templates. Nested overlays are searched separately. |
| `similar:"sereena"` | A fuzzy name, ID, tag, or README line match. The default cutoff is 75 on a 0–100 scale. Use `--min-score` to change it. |

Install `dotlayers[search]` to enable `grep:` and `similar:`. Regex searches
have a per-file timeout and a file size limit. Similarity uses textual
resemblance and returns the best field and score. It can recover typos and
approximate wording.

Operator precedence, from highest to lowest, is `NOT`, `AND`, `XOR`, `OR`.
Use parentheses to override it. Operators are case-insensitive. Chained
`XOR` matches when an odd number of operands match. Terms are evaluated against
the same overlay. A `file:` and a `grep:` term in one query can match different
files. Put the expression in single shell quotes where supported. Inside
a quoted term, escape a literal quote or backslash with a backslash.

Search matches each entry's own metadata and files. Dependencies selected
through `overlays` are separate entries when discoverable in the searched
catalog. For hosted HTTP manifests, search can also read a sibling README and
the single-file payloads declared by that manifest.

## Repository configuration

An optional `dotlayers.yaml` describes the project and any catalog it publishes.

```yaml
schema:
  version: 1
  kind: schema.krenzer.space/dotlayers/config/v1
sources:
  builtin: "builtin:"
  team: "git+https://example.org/team/overlays.git#ref=v1.2.0"
catalog:
  roots:
    - overlays
compose: overlays/project/compose.yaml
```

- **Sources** are named catalogs. Use an alias with repeatable `--source`
  or pass a local directory, a bundled entry, a Git URL, or an HTTP manifest
  directly. When `--source` is absent, search uses the configured local roots
  and named sources. With neither, it searches the bundled catalog.
- **Catalog roots** are repository-relative paths. In a Git source, a
  `dotlayers.yaml` at the selected revision advertises the roots. A specific
  `path` selector overrides discovery from that file. Omit `catalog`, set it
  to `null`, or use `{}` for a project that publishes no overlays.
- **Compose** selects the default for `plan`, `apply`, and `check`. Use a
  repository-relative path to `compose.yaml` or an inline composition mapping
  with the ordinary fields except `schema`. An inline composition contributes
  no files itself. Its overlay paths resolve relative to `dotlayers.yaml`.
  Omit `compose` or set it to `null` to require an explicit selection.
  Explicit `--entry` or `--source-root` takes precedence. Projects without
  `dotlayers.yaml` keep the existing bundled base default.

HTTP sources currently need an explicit manifest URL. A future catalog
index could advertise a set of hosted manifests from one location.

## Use results in a composition

The text output shows the source location and matching evidence. JSON results
include `entry` and `source_root`. Pass `entry` to `dotlayers plan --entry`,
and pass `source_root` to `--source-root` when it is present. For example:

```sh
dotlayers plan project --source-root /path/to/overlay-repo --entry overlays/project
dotlayers plan project --entry 'git+https://example.org/team/overlays.git#ref=v1.2.0&path=overlays/team'
```

The exit status is 0 for matches, 1 for a complete search with no matches,
and 2 for an invalid query or incomplete search. Incomplete searches can still
return matches from sources that were readable. Use the JSON `diagnostics`
field to distinguish partial results from an exhaustive search.
