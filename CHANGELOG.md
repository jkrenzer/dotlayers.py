# Changelog

## Unreleased

## 0.1.0a2

- Search overlays across multiple catalog sources and configure catalog sources
  for individual projects.
- Publish public version tags to TestPyPI automatically after CI passes.

## 0.1.0a1

- Rename the distribution, Python package, and CLI to `dotlayers`.
- Use the Dotlayers name in catalog schema identifiers, template context,
  and ownership records. Catalogs and installations from pre-release checkouts
  need explicit migration.

- Compose `AGENTS.md` and `.agents/` from ordered catalog overlays.
- Preview, apply, and check compositions, including managed-file updates
  and adoption of an existing `AGENTS.md`.
- Document overlay authoring, context merge rules, and the project workflow.
- Add friendly manifest names, IDs, persisted UUID4s, and simple or scoped tags.
- Scaffold new manifests and merge missing fields into existing manifests.
- Validate required and conflicting layers by ID, UUID, or tag. Manual
  override flags report the corresponding diagnostics at the end.
- Check local Markdown links and skill filename casing, and provide a
  repository-local project setup skill.
