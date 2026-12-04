# Skeleton

Generic keyed-parts templates for the composed Markdown files of an agent setup (other layers copy
the template for their own composed files: protocol, role guide, agents, skills): the root
`AGENTS.md` and the folder indexes `.agents/AGENTS.md`, `.agents/README.md`,
`.agents/context/AGENTS.md` and `.agents/scripts/AGENTS.md`. Every other layer fills them through
`<file>.yaml` contexts. The skeleton also holds the frame of these files (titles, the generic index
entries and rules) and the two plain `README.md` files of `context/` and `scripts/`.

Generic; no project names.

## Template

Each composed file has a copy of the same template (`<file>.j2`); dotlayers has no include. Keep the
copies identical. To compose another file, copy the template next to its path and add a
`<file>.yaml` here with `vars: {}` and its frame.

## Context schema

```yaml
vars:                       # placeholder values; `${name}` in any title, text or front matter
  project: the project
frontmatter:                # optional flat mapping, written first as YAML front matter
  name: example
sections:                   # keyed; sorted by order; null leaves a section out
  index:
    order: 300
    title: Index            # optional; heading level from `level`, default 2
    level: 2
    text: |                 # optional Markdown after the heading
      ...
    numbered: false         # list style of `items`; true numbers them 1., 2., ...
    items:                  # optional; keyed, sorted by order, null leaves one out
      README.md:
        order: 10
        text: |             # Markdown without the list marker or its indent
          `README.md`: human-facing overview.
        numbered: false     # style of the nested items
        items: {}           # nested items, same shape
    after: |                # optional Markdown after the list
      ...
    if_tag: communication   # optional on sections and items: shown only if the tag is provided
    unless_tag: memory      # optional: shown only if the tag is not provided
    if_layer: coworking-lanes   # optional: shown only if that layer is selected
    unless_layer: roles-records # optional: shown only if it is not
```

1. **Blocks.** Heading, `text`, the list and `after` are separated by one blank line; list items are
   tight. The template numbers items itself, so a layer can insert one without renumbering.
2. **Merging.** dotlayers merges the contexts of all layers in order: mappings merge, scalars
   replace. A layer adds an item by its section and item key, replaces a text by setting it again,
   and removes a section or item by setting it to `null`.
3. **Placeholders.** A generic layer writes `${name}` and sets a neutral default in `vars`; the
   project layer sets the project's value. Unknown names stay as they are.
4. **Provided tags.** A tag is provided when some selected layer declared a requirement on it and
   another selected layer matched it (soft requirements included). Use a pair of entries with the
   same order, one `if_tag` and one `unless_tag`, for a text and its fallback. `if_layer` and
   `unless_layer` test the IDs of selected layers that declare a requirement or conflict.
5. **Front matter.** Values are quoted where YAML needs it; a value that would make its line longer
   than 100 characters becomes a folded `>-` block wrapped at 100. mdformat's front-matter plugin
   keeps folded blocks. Front matter is linted as data by `.agents/scripts/front_matter_lint.py`
   (markdown-tools), not by the Markdown line-length rule.
6. **Ownership.** A section's `order` and `title` belong to the layer that owns the section; others
   only add items. Declare a requirement on the owning layer.

## Orders in `AGENTS.md`

| Order     | Section                                                   | Layer          |
| --------- | --------------------------------------------------------- | -------------- |
| 100       | Agent instructions (title, preamble)                      | skeleton       |
| 200       | Repository index                                          | skeleton       |
| 300       | Rules                                                     | skeleton       |
| 310 - 360 | Memory, context, sessions, folders, git, Markdown writing | rules-core     |
| 400       | Tooling notes                                             | skeleton       |
| 410 - 420 | Serena, language servers                                  | protonotary    |
| 430 - 470 | mdq, jq, combining, lookup helpers, Markdown formatting   | markdown-tools |

Folder indexes use 100 for the title, then 100 steps per section; items use steps of 10.
