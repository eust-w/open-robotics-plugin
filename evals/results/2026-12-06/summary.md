# Eval results (2026-12-06)

## Trigger

| Harness | Overall | Should trigger (right skill) | Should not trigger | Median s | Tokens reported |
|---|---|---|---|---|---|
| codex | 49/50 (98%) | 36/37 (97%) | 13/13 (100%) | 5.9 | 104054 |

Misses:

| Harness | Case | Expected | Answered |
|---|---|---|---|
| codex | t11 | `mujoco-playground` | `sim2real-gauntlet` |

## Held-out cases

Cases added after a change and written before its results were seen, to check the change did not just fit the earlier misses.

| Harness | Held-out passed |
|---|---|
| codex | 9/9 (100%) |

