# Changelog

## v0.1.0b1 (2026-12-04)

### Feat

- **release**: prepare production PyPI publishing
- add pre-push hook to require local tags for version increases

## v0.1.0a3 (2026-12-03)

- Run pytest with four workers and select relevant tests from staged changes.
  Run full local coverage from a temporary filesystem snapshot on Linux 9p
  checkouts.
- Report slow test phases and add opt-in benchmarks for the main CLI workflows.
- Reduce filesystem calls during overlay discovery and resolution while
  continuing to reject symlinks, junctions, and paths outside the catalog.
- Reject rooted Windows paths in project configuration with a diagnostic that
  identifies `dotlayers.yaml`.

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
