# Use constraint results in templates

Set `soft: true` on a requirement or conflict to make it advisory. An
unmet soft requirement or matched soft conflict prints its description
as a warning and allows composition to continue. When the description
is omitted, the warning names the type of check. The manual flags
continue to apply to blocking declarations.

```yaml
requirements:
  - tag: communication
    soft: true
    description: Add a communication tool to simplify team coordination.
conflicts:
  - tag: {communication: teams}
    soft: true
    description: Agree on a default channel if both tools are available.
```

Every Jinja template receives `dot_agents.requirements` and
`dot_agents.conflicts`. Each list contains all declarations from all
selected layers in traversal order, including declarations that caused
no warning. The lists are empty when nothing is declared.

| Field | Meaning |
| --- | --- |
| `layer_id` | Manifest ID of the layer that declared the check. |
| `id`, `uuid`, or `tag` | The original selector. UUIDs appear as strings and tags keep their YAML shape. |
| `soft` | Whether the declaration is advisory. |
| `description` | Optional rationale, or null. |
| `matched` | Whether another selected layer matches the selector. |
| `satisfied` | Whether the declaration passed. A requirement passes on a match. A conflict passes when there is no match. |

The flags change whether rendering can proceed. The reported states
continue to reflect the layers actually selected.

```jinja
{% for requirement in dot_agents.requirements %}
{% if requirement.layer_id == 'coworking' and requirement.tag is defined
      and requirement.tag == 'communication' and requirement.satisfied %}
See the team coordination guide for contact details.
{% endif %}
{% endfor %}
```

Use `dot_agents` only for this generated context. Choose a different
top-level key in YAML template sidecars.

## Combine selectors

Use `and` when every child must match and `or` when any child can match.
Each group takes a nonempty list of selectors or further groups. At the
top level, every requirement must pass, and any matching conflict can
trigger a diagnostic.

```yaml
requirements:
  - or:
      - id: coworking
      - and:
          - tag: communication
          - tag: coordination
    description: Select coworking or both coordination capabilities.
conflicts:
  - and:
      - tag: {communication: mail}
      - tag: {communication: teams}
    soft: true
    description: Agree on one default channel.
```

Children can match different selected layers. A nested group's
`matched` value is computed before the top-level requirement or conflict
interprets it. Use `soft` and `description` on the top-level entry to
control its warning or blocking behavior. Nested descriptions and flags
are available as metadata in Jinja. They leave Boolean evaluation unchanged.

In Jinja, a group result has an `and` or `or` key containing its evaluated
child results. Use bracket notation such as `group['and']` to access
that list.
