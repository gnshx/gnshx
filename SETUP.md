# Profile banner

Run `python3 scripts/generate_metrics.py` from the repository root with Python 3.12. The workflow runs daily at 04:17 UTC and supports manual dispatch.

The SVG uses an opaque background for consistent contrast in both GitHub themes. The wireframe is a projected trefoil. The 52 bars below it show public calendar contributions in consecutive seven-day periods, oldest first. Height is relative to the busiest week. Gray marks a zero count. GitHub counts contributions beyond commits.

If the calendar omits a date or count, generation fails before replacing the banner.
