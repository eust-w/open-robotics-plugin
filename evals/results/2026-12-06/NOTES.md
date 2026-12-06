# Run notes, 2026-12-06

Trigger suite only, Codex CLI 0.165, same setup as
[2026-11-30b](../2026-11-30b/NOTES.md), now with all 27 skills installed.
Numbers are in [summary.md](summary.md).

## What changed

`t36` (low-poly tree in Blender for a mobile game) was the last held-out miss:
it picked `blender-creation`. Because this run tunes against it, `t36` is no
longer held out (its case now says so), and four new held-out cases were
written before the change and before this run:

| Case | Request | Should pick |
|---|---|---|
| `t47` | rig and animate a Blender character for a short film | none of ours |
| `t48` | brushed-metal Blender material for a product render | none of ours |
| `t49` | simulation-ready MuJoCo drawer cabinet modeled in Blender | `blender-creation` |
| `t50` | export a Blender scene to glTF for three.js | none of ours |

`t49` is there to catch the obvious failure of the fix: making the skill so
narrow that real requests stop picking it.

The compact description of `blender-creation` now leads with the exclusion,
so it survives the 40-character cut:

- before: "MuJoCo sim assets only, built in Blender: ..."
- after: "MuJoCo-only, not games/renders: Blender-built sim assets (MJCF/.mjz), ..."

## Result

| | 2026-11-30b | This run |
|---|---|---|
| All trigger cases | 36/38 | 49/50 (38 of the same cases plus 8 MuJoCo and 4 new) |
| Should not trigger | 9/10 | 13/13 |
| Held-out | 5/6 trigger cases | 9/9 |

All six Blender cases are right: `t01`, `t02`, `t34`, `t49` pick
`blender-creation`; `t28`, `t36`, `t47`, `t48`, `t50` pick none of ours.

The one miss is `t11` (run the same pick routine on the simulated and the
real SO-101), which picked `sim2real-gauntlet`, as it has in two of three
runs. It sits between three skills and was not tuned.

## Caveats

One run, one call per case. The four new held-out cases were written by the
same person who wrote the fix, and all concern Blender.
