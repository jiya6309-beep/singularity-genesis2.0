# Validation log

This file records evidence that our work really runs and produces the claimed results.
Each case has a stable ID, an expected result calculated independently, an observed result,
and a status. Keep `Not run` until there is real evidence.

## Week 0 — Repository setup

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W0-A | Shared repo exists with collaborators added | Repo with both members | Public repo `jiya6309-beep/singularity-genesis2.0`; Jiaa is owner, `@maybenirav` is collaborator | Pass |
| W0-B | `main` is protected by a ruleset | PR required, 1 approval, no force push | Ruleset `protect-main` active on `main`: pull request with 1 approval, block force push, block deletion. PR #1 was merged before the ruleset became active and has no recorded approval; PR #2 was merged after it with an approval | Pass |
| W0-C | `.gitignore`, `CODEOWNERS`, PR template present | All three files on `main` | All three files on `main` (PR #1, merge commit `cd3f6d0`) | Pass |
| W0-D | Nirav merges one pull request | Merged PR by Nirav | PR #2 merged by `@maybenirav` (merge commit `fb55b35`) | Pass |
| W0-E | Jiaa merges one pull request | Merged PR by Jiaa | PR #1 merged by `@jiya6309-beep` (merge commit `cd3f6d0`) | Pass |

## Run record

- Date and reviewer: 2026-12-18. PR #2 approved by `@maybenirav`. PR #1 merged before the ruleset was active, so it has no recorded approval.
- Commit, OS and Python version: `fb55b35` on `main`; Windows; Python not used in Week 0.
- Evidence: https://github.com/jiya6309-beep/singularity-genesis2.0/pull/1 and https://github.com/jiya6309-beep/singularity-genesis2.0/pull/2

## Limits

Week 0 checks cover repository setup only. No data or code checks exist yet.