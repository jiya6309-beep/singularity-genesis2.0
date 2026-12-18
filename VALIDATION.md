# Validation log

This file records evidence that our work really runs and produces the claimed results.
Each case has a stable ID, an expected result calculated independently, an observed result,
and a status. Keep `Not run` until there is real evidence.

## Week 0 — Repository setup

| ID | Claim | Expected | Observed | Status |
| -- | ----- | -------- | -------- | ------ |
| W0-A | Shared repo exists with collaborators added | Repo with both members | - | Not run |
| W0-B | `main` is protected by a ruleset | PR required, 1 approval, no force push | - | Not run |
| W0-C | `.gitignore`, `CODEOWNERS`, PR template present | All three files on `main` | - | Not run |
| W0-D | Nirav merges one pull request | Merged PR by Nirav | - | Not run |
| W0-E | Jiaa merges one pull request | Merged PR by Jiaa | - | Not run |

## Run record

- Date and reviewer: [fill after running]
- Commit, OS and Python version: [record exact values]
- Evidence: [link to the saved run log or PR links]

## Limits

Week 0 checks cover repository setup only. No data or code checks exist yet.