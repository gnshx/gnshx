#!/usr/bin/env python3
"""Generate theme-aware GitHub activity dashboard SVGs for a user profile."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "gnshx-profile-metrics/1.0"

LANGUAGE_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Go": "#00ADD8",
    "C++": "#F34B7D",
    "C": "#555555",
    "Shell": "#89E051",
    "Jupyter Notebook": "#DA5B0B",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Rust": "#DEA584",
    "Java": "#B07219",
    "TeX": "#3D6117",
    "Dockerfile": "#384D54",
    "SQL": "#E38C00",
}

THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg_start": "#0d1117",
        "bg_end": "#0b0f15",
        "border": "#30363d",
        "divider": "#21262d",
        "tile_bg": "#161b22",
        "tile_border": "#262c36",
        "accent": "#58a6ff",
        "text_primary": "#f0f6fc",
        "text_secondary": "#8b949e",
        "text_muted": "#6e7681",
        "bar_bg": "#21262d",
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "cell_border": "#1b1f23",
    },
    "light": {
        "bg_start": "#ffffff",
        "bg_end": "#f6f8fa",
        "border": "#d0d7de",
        "divider": "#eaeef2",
        "tile_bg": "#f6f8fa",
        "tile_border": "#d8dee4",
        "accent": "#0969da",
        "text_primary": "#1f2328",
        "text_secondary": "#57606a",
        "text_muted": "#6e7781",
        "bar_bg": "#eaeef2",
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "cell_border": "#e1e4e8",
    },
}


@dataclass
class ProfileMetrics:
    """Aggregated GitHub metrics used to render the activity dashboard."""

    username: str
    public_repos: int
    non_fork_repos: int
    total_stars: int
    total_contributions: int
    calendar_days: list[tuple[dt.date, int]]  # (date, level 0..4)
    languages: list[tuple[str, int, float]]  # (name, value, pct)
    language_unit: str  # "bytes" or "repos"
    updated_utc: str


def _http_get(url: str, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def _http_post_json(url: str, payload: dict[str, Any], token: str) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _level_from_count(count: int, max_count: int) -> int:
    if count <= 0:
        return 0
    if max_count <= 4:
        return min(count, 4)
    ratio = count / max_count
    if ratio <= 0.25:
        return 1
    if ratio <= 0.50:
        return 2
    if ratio <= 0.75:
        return 3
    return 4


def _fetch_graphql(username: str, token: str) -> ProfileMetrics:
    query = """
    query($login: String!, $cursor: String) {
      user(login: $login) {
        repositories(
          first: 100
          after: $cursor
          privacy: PUBLIC
          ownerAffiliations: OWNER
        ) {
          totalCount
          pageInfo {
            hasNextPage
            endCursor
          }
          nodes {
            name
            isFork
            stargazerCount
            primaryLanguage { name }
            languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }

    repos: list[dict[str, Any]] = []
    calendar_raw: list[tuple[dt.date, int]] = []
    total_contributions = 0
    public_repos_count = 0
    cursor: str | None = None

    while True:
        res = _http_post_json(
            "https://api.github.com/graphql",
            {"query": query, "variables": {"login": username, "cursor": cursor}},
            token,
        )
        if "errors" in res:
            raise RuntimeError(f"GraphQL errors: {res['errors']}")
        user = res["data"]["user"]
        if user is None:
            raise RuntimeError(f"GitHub user '{username}' not found")

        repo_conn = user["repositories"]
        public_repos_count = repo_conn["totalCount"]
        repos.extend(repo_conn["nodes"])

        if not calendar_raw:
            cal = user["contributionsCollection"]["contributionCalendar"]
            total_contributions = int(cal["totalContributions"])
            for week in cal["weeks"]:
                for day in week["contributionDays"]:
                    d = dt.date.fromisoformat(day["date"])
                    lvl = level_map.get(day["contributionLevel"], 0)
                    calendar_raw.append((d, lvl))

        page_info = repo_conn["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        cursor = page_info["endCursor"]

    non_fork = [r for r in repos if not r["isFork"]]
    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repos)

    lang_bytes: dict[str, int] = {}
    for repo in non_fork:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + int(edge["size"])

    languages = _rank_languages(lang_bytes)
    calendar_raw.sort(key=lambda item: item[0])

    return ProfileMetrics(
        username=username,
        public_repos=public_repos_count,
        non_fork_repos=len(non_fork),
        total_stars=total_stars,
        total_contributions=total_contributions,
        calendar_days=calendar_raw,
        languages=languages,
        language_unit="bytes",
        updated_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    )


def _fetch_rest_fallback(username: str, token: str | None) -> ProfileMetrics:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    user_data = json.loads(
        _http_get(f"https://api.github.com/users/{username}", headers=headers).decode("utf-8")
    )
    public_repos_count = int(user_data.get("public_repos", 0))

    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = json.loads(
            _http_get(
                f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&page={page}",
                headers=headers,
            ).decode("utf-8")
        )
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    non_fork = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)

    # Fetch per-repo language bytes only when authenticated to avoid exhausting unauthenticated rate limits.
    lang_bytes: dict[str, int] = {}
    lang_repos: dict[str, int] = {}
    rate_limited = not bool(token)
    for repo in non_fork:
        primary = repo.get("language")
        if primary:
            lang_repos[primary] = lang_repos.get(primary, 0) + 1
        if rate_limited:
            continue
        try:
            langs = json.loads(
                _http_get(
                    f"https://api.github.com/repos/{username}/{repo['name']}/languages",
                    headers=headers,
                ).decode("utf-8")
            )
            for name, byte_count in langs.items():
                lang_bytes[name] = lang_bytes.get(name, 0) + int(byte_count)
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                rate_limited = True
            else:
                raise

    if lang_bytes and not rate_limited:
        languages = _rank_languages(lang_bytes)
        language_unit = "bytes"
    else:
        languages = _rank_languages(lang_repos)
        language_unit = "repos"

    # Fetch public contribution calendar HTML fragment
    contrib_html = _http_get(f"https://github.com/users/{username}/contributions").decode(
        "utf-8", errors="ignore"
    )
    total_match = re.search(r"([\d,]+)\s+contributions\s+in\s+the\s+last\s+year", contrib_html)
    total_contributions = int(total_match.group(1).replace(",", "")) if total_match else 0

    cells = re.findall(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d+)"',
        contrib_html,
    )
    calendar_days = [(dt.date.fromisoformat(d), int(lvl)) for d, lvl in cells]
    calendar_days.sort(key=lambda item: item[0])

    return ProfileMetrics(
        username=username,
        public_repos=public_repos_count or len(repos),
        non_fork_repos=len(non_fork),
        total_stars=total_stars,
        total_contributions=total_contributions,
        calendar_days=calendar_days,
        languages=languages,
        language_unit=language_unit,
        updated_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    )


def _mock_metrics(username: str) -> ProfileMetrics:
    today = dt.date(2026, 12, 5)
    start = today - dt.timedelta(days=364)
    calendar_days: list[tuple[dt.date, int]] = []
    total = 0
    for i in range(365):
        d = start + dt.timedelta(days=i)
        # Deterministic pseudo-activity pattern
        seed = (i * 17 + d.weekday() * 7) % 19
        if seed in (0, 1, 2):
            lvl = 4
            total += 7
        elif seed in (3, 4, 5, 6):
            lvl = 3
            total += 4
        elif seed in (7, 8, 9, 10):
            lvl = 2
            total += 2
        elif seed in (11, 12, 13):
            lvl = 1
            total += 1
        else:
            lvl = 0
        calendar_days.append((d, lvl))

    raw_langs = {
        "Python": 540_000,
        "TypeScript": 410_000,
        "JavaScript": 210_000,
        "Go": 95_000,
        "C++": 62_000,
        "Shell": 28_000,
    }
    return ProfileMetrics(
        username=username,
        public_repos=38,
        non_fork_repos=35,
        total_stars=14,
        total_contributions=total,
        calendar_days=calendar_days,
        languages=_rank_languages(raw_langs),
        language_unit="bytes",
        updated_utc=today.isoformat(),
    )


def _rank_languages(counts: dict[str, int], limit: int = 6) -> list[tuple[str, int, float]]:
    total = sum(counts.values())
    if total <= 0:
        return []
    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    top = ordered[:limit]
    other = sum(v for _, v in ordered[limit:])
    if other > 0 and len(top) == limit:
        top = top[: limit - 1] + [("Other", sum(v for _, v in ordered[limit - 1 :]))]
    return [(name, val, (val / total) * 100.0) for name, val in top]


def _build_week_columns(
    calendar_days: list[tuple[dt.date, int]], max_weeks: int = 53
) -> list[list[tuple[dt.date, int] | None]]:
    if not calendar_days:
        return []
    # GitHub week runs Sunday (row 0) through Saturday (row 6).
    columns: list[list[tuple[dt.date, int] | None]] = []
    current_col: list[tuple[dt.date, int] | None] = [None] * 7
    started = False

    for d, lvl in calendar_days:
        row = (d.weekday() + 1) % 7  # Sun=0, Mon=1, ..., Sat=6
        if row == 0 and started:
            columns.append(current_col)
            current_col = [None] * 7
        current_col[row] = (d, max(0, min(4, lvl)))
        started = True

    if any(cell is not None for cell in current_col):
        columns.append(current_col)

    return columns[-max_weeks:]


def render_activity_svg(metrics: ProfileMetrics, theme_name: str) -> str:
    """Render a clean, GitHub-compatible activity dashboard SVG for a theme."""
    t = THEMES[theme_name]
    font_sans = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

    # KPI values
    kpis = [
        ("PUBLIC REPOS", str(metrics.public_repos), f"{metrics.non_fork_repos} non-fork"),
        ("STARS EARNED", f"{metrics.total_stars:,}", "public repos"),
        ("CONTRIBUTIONS", f"{metrics.total_contributions:,}", "last 12 months"),
    ]

    kpi_svg_parts: list[str] = []
    kpi_start_x = 684
    kpi_w = 152
    kpi_gap = 14
    for idx, (label, val, sub) in enumerate(kpis):
        x = kpi_start_x + idx * (kpi_w + kpi_gap)
        kpi_svg_parts.append(
            f'<rect x="{x}" y="22" width="{kpi_w}" height="62" rx="10" '
            f'fill="{t["tile_bg"]}" stroke="{t["tile_border"]}" stroke-width="1"/>'
            f'<text x="{x + 14}" y="40" fill="{t["text_muted"]}" font-family="{font_sans}" '
            f'font-size="10" font-weight="700" letter-spacing="0.8">{html.escape(label)}</text>'
            f'<text x="{x + 14}" y="66" fill="{t["text_primary"]}" font-family="{font_sans}" '
            f'font-size="22" font-weight="700">{html.escape(val)}</text>'
            f'<text x="{x + kpi_w - 12}" y="65" text-anchor="end" fill="{t["text_muted"]}" '
            f'font-family="{font_sans}" font-size="10.5">{html.escape(sub)}</text>'
        )

    # Contribution calendar
    columns = _build_week_columns(metrics.calendar_days, max_weeks=53)
    cal_x = 68
    cal_y = 156
    cell = 10.5
    gap = 3.0
    step = cell + gap

    month_labels: list[str] = []
    last_label_col = -4
    last_month = None
    for col_idx, col in enumerate(columns):
        days_in_col = [c[0] for c in col if c is not None]
        if not days_in_col:
            continue
        # Use the end of the week for col 0 if it starts near month-end so a 1-day stub doesn't hide the next month.
        ref_day = days_in_col[-1] if col_idx == 0 and days_in_col[0].day > 25 else days_in_col[0]
        if ref_day.month != last_month and (col_idx - last_label_col) >= 3:
            mx = cal_x + col_idx * step
            month_labels.append(
                f'<text x="{mx:.1f}" y="145" fill="{t["text_muted"]}" '
                f'font-family="{font_sans}" font-size="10.5">{ref_day.strftime("%b")}</text>'
            )
            last_label_col = col_idx
            last_month = ref_day.month
        elif ref_day.month != last_month:
            last_month = ref_day.month

    day_labels = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    day_label_svg = "".join(
        f'<text x="36" y="{cal_y + row * step + 8.5:.1f}" fill="{t["text_muted"]}" '
        f'font-family="{font_sans}" font-size="10">{label}</text>'
        for row, label in day_labels
    )

    cells_svg: list[str] = []
    for col_idx, col in enumerate(columns):
        cx = cal_x + col_idx * step
        for row_idx, item in enumerate(col):
            if item is None:
                continue
            d, lvl = item
            cy = cal_y + row_idx * step
            fill = t["levels"][lvl]
            cells_svg.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="2.2" '
                f'fill="{fill}"><title>{d.isoformat()}: level {lvl}</title></rect>'
            )

    cal_right_x = cal_x + max(len(columns), 1) * step - gap
    legend_x = cal_right_x - (5 * 13 - 3) - 34
    legend_svg = [
        f'<text x="{legend_x - 8:.1f}" y="269" text-anchor="end" fill="{t["text_muted"]}" '
        f'font-family="{font_sans}" font-size="10.5">Less</text>'
    ]
    for idx, lvl_color in enumerate(t["levels"]):
        lx = legend_x + idx * 13
        legend_svg.append(
            f'<rect x="{lx:.1f}" y="260" width="10" height="10" rx="2" fill="{lvl_color}"/>'
        )
    legend_svg.append(
        f'<text x="{legend_x + 5 * 13 + 4:.1f}" y="269" fill="{t["text_muted"]}" '
        f'font-family="{font_sans}" font-size="10.5">More</text>'
    )

    # Language breakdown
    lang_x = 834
    bar_w = 330
    bar_y = 144
    bar_segments: list[str] = []
    lang_rows: list[str] = []

    if metrics.languages:
        cursor_x = float(lang_x)
        for idx, (name, _val, pct) in enumerate(metrics.languages):
            color = LANGUAGE_COLORS.get(name, "#8b949e")
            seg_w = (
                (lang_x + bar_w - cursor_x)
                if idx == len(metrics.languages) - 1
                else max(2.0, bar_w * (pct / 100.0))
            )
            bar_segments.append(
                f'<rect x="{cursor_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="10" fill="{color}"/>'
            )
            cursor_x += seg_w

            ry = 178 + idx * 19
            lang_rows.append(
                f'<circle cx="{lang_x + 5}" cy="{ry - 3.5}" r="4.5" fill="{color}"/>'
                f'<text x="{lang_x + 17}" y="{ry}" fill="{t["text_primary"]}" '
                f'font-family="{font_sans}" font-size="12" font-weight="500">{html.escape(name)}</text>'
                f'<text x="{lang_x + bar_w}" y="{ry}" text-anchor="end" fill="{t["text_secondary"]}" '
                f'font-family="{font_sans}" font-size="12" font-weight="600">{pct:.1f}%</text>'
            )
    else:
        lang_rows.append(
            f'<text x="{lang_x}" y="178" fill="{t["text_muted"]}" '
            f'font-family="{font_sans}" font-size="12">No language data available yet.</text>'
        )

    lang_caption = (
        "LANGUAGES · PUBLIC NON-FORK REPOS"
        if metrics.language_unit == "bytes"
        else "PRIMARY LANGUAGES · NON-FORK REPOS"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-labelledby="activity-{theme_name}-title activity-{theme_name}-desc">
  <title id="activity-{theme_name}-title">@{html.escape(metrics.username)} GitHub Activity Dashboard</title>
  <desc id="activity-{theme_name}-desc">{metrics.public_repos} public repositories, {metrics.total_stars} stars, and {metrics.total_contributions} contributions in the last 12 months.</desc>
  <defs>
    <clipPath id="activity-card-clip-{theme_name}">
      <rect x="1" y="1" width="1198" height="318" rx="14"/>
    </clipPath>
    <clipPath id="lang-bar-clip-{theme_name}">
      <rect x="{lang_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5"/>
    </clipPath>
    <linearGradient id="activity-bg-{theme_name}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t["bg_start"]}"/>
      <stop offset="100%" stop-color="{t["bg_end"]}"/>
    </linearGradient>
  </defs>

  <g clip-path="url(#activity-card-clip-{theme_name})">
    <rect x="0" y="0" width="1200" height="320" fill="url(#activity-bg-{theme_name})"/>
  </g>
  <rect x="1" y="1" width="1198" height="318" rx="14" fill="none" stroke="{t["border"]}" stroke-width="1.5"/>

  <!-- Header -->
  <text x="36" y="42" fill="{t["accent"]}" font-family="{font_sans}" font-size="12" font-weight="700" letter-spacing="1.1">DEVELOPMENT ACTIVITY / @{html.escape(metrics.username)}</text>
  <text x="36" y="72" fill="{t["text_primary"]}" font-family="{font_sans}" font-size="22" font-weight="700">Contribution Calendar &amp; Language Footprint</text>

  {''.join(kpi_svg_parts)}

  <line x1="36" y1="100" x2="1164" y2="100" stroke="{t["divider"]}" stroke-width="1"/>

  <!-- Left panel: Contribution heatmap -->
  <text x="36" y="124" fill="{t["text_secondary"]}" font-family="{font_sans}" font-size="11" font-weight="700" letter-spacing="0.8">52-WEEK CONTRIBUTION HEATMAP</text>
  {''.join(month_labels)}
  {day_label_svg}
  {''.join(cells_svg)}
  <text x="{cal_x}" y="269" fill="{t["text_muted"]}" font-family="{font_sans}" font-size="10.5">{metrics.total_contributions:,} contributions across the last 12 months</text>
  {''.join(legend_svg)}

  <!-- Vertical divider -->
  <line x1="808" y1="114" x2="808" y2="274" stroke="{t["divider"]}" stroke-width="1"/>

  <!-- Right panel: Languages -->
  <text x="{lang_x}" y="124" fill="{t["text_secondary"]}" font-family="{font_sans}" font-size="11" font-weight="700" letter-spacing="0.8">{lang_caption}</text>
  <rect x="{lang_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5" fill="{t["bar_bg"]}"/>
  <g clip-path="url(#lang-bar-clip-{theme_name})">
    {''.join(bar_segments)}
  </g>
  {''.join(lang_rows)}

  <!-- Footer -->
  <line x1="36" y1="286" x2="1164" y2="286" stroke="{t["divider"]}" stroke-width="1"/>
  <text x="36" y="305" fill="{t["text_muted"]}" font-family="{font_sans}" font-size="10.5">Generated automatically via GitHub API &#183; Scheduled refresh twice weekly</text>
  <text x="1164" y="305" text-anchor="end" fill="{t["text_muted"]}" font-family="{font_sans}" font-size="10.5">Updated {html.escape(metrics.updated_utc)} UTC</text>
</svg>
"""


def collect_metrics(username: str, use_mock: bool = False) -> ProfileMetrics:
    """Collect GitHub metrics via GraphQL (when token is set), REST fallback, or mock data."""
    if use_mock:
        return _mock_metrics(username)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            return _fetch_graphql(username, token)
        except Exception as exc:
            print(f"Warning: GraphQL fetch failed ({exc}); falling back to REST.", file=sys.stderr)

    return _fetch_rest_fallback(username, token)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate GitHub profile activity SVGs.")
    parser.add_argument("--username", default="gnshx", help="GitHub username (default: gnshx)")
    parser.add_argument("--output-dir", default="assets", help="Output directory (default: assets)")
    parser.add_argument("--mock", action="store_true", help="Use deterministic mock data")
    args = parser.parse_args()

    metrics = collect_metrics(args.username, use_mock=args.mock)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme in ("dark", "light"):
        svg = render_activity_svg(metrics, theme)
        out_path = out_dir / f"activity-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path}")

    print(
        f"Summary for @{metrics.username}: {metrics.public_repos} public repos "
        f"({metrics.non_fork_repos} non-fork), {metrics.total_stars} stars, "
        f"{metrics.total_contributions} contributions ({metrics.language_unit})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
