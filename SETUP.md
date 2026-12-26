# Profile butterfly

Run `python3 scripts/generate_metrics.py` from the repository root with Python 3.12. The daily GitHub Actions workflow runs at 04:17 UTC and also supports manual dispatch.

The generator reads the public GitHub contribution calendar and groups its latest 364 days into 52 seven-day periods. The chart runs from oldest to newest. Each mirrored pair of cells shows one week. The newest 13 weeks occupy the outer band. Color thresholds are 0, 1, 5, 15, 30, 60 and 120 weekly contributions.

If GitHub changes the calendar markup or omits dates, generation fails before replacing the published assets.
