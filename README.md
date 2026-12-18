# Singularity — Genesis 2.0 (Fintech Track)

CEV x ACM SVNIT event. "Build the market. Then beat it."

This repository holds our team's work for the fintech track: data pipeline, backtester,
exchange, bots and research. Week 0 sets up the repo. Week 1 builds the data pipeline.

## Team

See [TEAM.md](./TEAM.md).

## Repository layout

| Folder | What it holds | Validator |
| ------ | ------------- | --------- |
| `data/` | NSE price pipeline, raw files, clean table | see `.github/CODEOWNERS` |
| `backtester/` | Backtesting engine | see `.github/CODEOWNERS` |
| `exchange/` | Exchange and matching engine | see `.github/CODEOWNERS` |
| `bots/` | Market-making bot and other bots | see `.github/CODEOWNERS` |
| `research/` | Alphas, strategy notes, research | see `.github/CODEOWNERS` |

Evidence for every component is recorded in [VALIDATION.md](./VALIDATION.md).

## How we work

- Nobody commits to `main` directly. Every change goes through a branch and a pull request.
- The validator named in `.github/CODEOWNERS` reviews the pull request.
- Commit small and often, from your own account.