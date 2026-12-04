# Coworking v2 proposal

A catalog proposed for discussion: a coworking core with add-on layers, a role catalogue with
merging and splitting of roles, and a keyed-sections template. See [PROPOSAL.md](PROPOSAL.md) for
the design, the relation to the built-in modules and the open points.

The layers live in `catalog/` and are not part of the built-in catalog. They were built and used
in [protonotary.py](https://github.com/jkrenzer/protonotary.py) first; that repository keeps a
project layer on top of them, which is not included here.

## Try it

```bash
dotlayers apply --source-root proposals/coworking-v2/catalog --entry coworking-light <project>
dotlayers apply --source-root proposals/coworking-v2/catalog --entry coworking-full <project>
dotlayers check --source-root proposals/coworking-v2/catalog --entry coworking-full <project>
```

`coworking-light` composes the core and the role guide (23 files); `coworking-full` adds every
add-on (38 files). Both apply and check cleanly with dotlayers v0.1.0a3; `check` warns that no
communication or memory provider is selected, which is the intended fallback.

## Known dependencies

The proposal relies on fixes for issues #5 (file modes), #7 (adopting identical files) and #9
(Claude adapter front matter), addressed in pull request #12.
