# Profile Setup & Maintenance

This repository powers the `@gnshx` GitHub profile README, theme-aware SVG banners, and automated activity dashboard.

## Structure

- `README.md` — Recruiter- and engineer-focused portfolio overview using `<picture>` tags for automatic dark/light theme switching.
- `assets/header-dark.svg`, `assets/header-light.svg` — Theme-matched profile header banners.
- `assets/contribution-snake-dark.svg`, `assets/contribution-snake-light.svg` — Auto-generated contribution calendar, KPI summary, and language breakdown.
- `scripts/generate_metrics.py` — Zero-dependency Python 3 script that fetches GitHub GraphQL/REST metrics and renders both activity SVGs.
- `.github/workflows/update-metrics.yml` — Scheduled workflow (runs twice weekly + manual dispatch) that refreshes the activity SVGs.

## Manual Refresh

Run locally against live GitHub data (uses `GITHUB_TOKEN` if exported, otherwise falls back to public REST + contribution calendar):

```bash
python3 scripts/generate_metrics.py --username gnshx --output-dir assets
```

To test rendering with deterministic offline mock data:

```bash
python3 scripts/generate_metrics.py --mock --output-dir assets
```

In GitHub Actions, open **Actions → Refresh profile metrics → Run workflow** to trigger an immediate update. Make sure **Settings → Actions → General → Workflow permissions** allows **Read and write permissions** (the workflow also requests `contents: write`).

## Recommended Pinned Repositories

Pin these six repositories on [github.com/gnshx](https://github.com/gnshx):

1. `FAIR-LAB`
2. `Agentic-RAG-with-Multilevel-Feedback`
3. `amazon-ml-2026`
4. `Nebius-x-NVIDIA-Global-AI-Hackathon`
5. `Amazon-Developer-Hackathon`
6. `CodePulse`
