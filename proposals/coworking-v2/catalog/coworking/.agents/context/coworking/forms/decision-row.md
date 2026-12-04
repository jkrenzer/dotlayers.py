# Decision row (form)

One row per decision, appended to `<state folder>/decisions.md` by the coordinator when it is taken.
Only the maintainer's own words decide; quote them verbatim.

```markdown
| Date | Item | Words (verbatim) | State | Applied in |
| --- | --- | --- | --- | --- |
| 2026-01-31 | F-14 | "…" | decided | implementer-a, records D0012 |
```

- **State:** `proposed`, `decided`, `reversed by <row>` or `superseded by <row>`.
- **Coordinator approvals:** a major's proposal approved by the coordinator within decided design is
  a `proposed` row whose words name the coordinator; it is not a maintainer decision.
- **Proposed rows:** a role may propose a row (for example an interviewer, where installed); it
  stays `proposed` until the coordinator has the maintainer's words.
