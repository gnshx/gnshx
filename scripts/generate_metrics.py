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
    """Isometric contribution city and language composition. Heights encode GitHub intensity levels."""
    t = THEMES[theme_name]
    dark = theme_name == "dark"
    top = ["#30363d", "#216e39", "#2da44e", "#56d364", "#7ee787"] if dark else ["#e2e8ef", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
    left = ["#21262d", "#0e4429", "#116329", "#238636", "#2da44e"] if dark else ["#c5ced8", "#6abe7b", "#259e45", "#24853d", "#124b29"]
    right = ["#161b22", "#0c3621", "#0e4429", "#196c2e", "#238636"] if dark else ["#d3dae2", "#7ed88e", "#32b154", "#258d42", "#195d31"]
    p = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 340" width="900" height="340" role="img" aria-labelledby="title desc">']
    p.append('<title id="title">GitHub contribution city and languages</title>')
    p.append(f'<desc id="desc">{metrics.total_contributions:,} contributions in the last year; building height represents activity intensity, not exact count. Languages are a repository composition metric.</desc>')
    def rect(x,y,w,h,fill,rx=0):
        p.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rx}" fill="{fill}"/>')
    def text(x,y,value,size=12,color=None,bold=False,anchor="start"):
        p.append(f'<text x="{x}" y="{y}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{anchor}" fill="{color or t["text_primary"]}">{html.escape(str(value))}</text>')
    def polygon(points,fill):
        p.append(f'<polygon points="' + " ".join(f"{x:.2f},{y:.2f}" for x,y in points) + f'" fill="{fill}"/>')
    rect(0,0,900,340,t["bg_start"],14)
    p.append(f'<rect x="0.75" y="0.75" width="898.5" height="338.5" rx="14" fill="none" stroke="{t["border"]}"/>')
    text(24,28,"DEVELOPMENT ACTIVITY",10,t["accent"],True)
    text(24,55,"Contribution city",24,bold=True)
    text(620,30,f"{metrics.public_repos} public repos",12,t["text_secondary"],False,"end")
    text(876,30,f"{metrics.total_contributions:,} contributions",14,t["text_primary"],True,"end")
    text(24,76,"Last 12 months · height = contribution intensity",11,t["text_secondary"])
    p.append(f'<path d="M24 90 H876 M630 102 V295 M24 307 H876" stroke="{t["border"]}" stroke-width="1" fill="none"/>')
    cols = _build_week_columns(metrics.calendar_days)
    cells = [(i,j,day,level) for i,col in enumerate(cols) for j,c in enumerate(col) if c is not None for day,level in [c]]
    for i,j,day,level in sorted(cells,key=lambda c:c[0]*2.35+c[1]*5.3):
        x,y=100+i*9.8-j*10.2,117+i*2.35+j*5.3
        h=[2,8,16,27,40][level]
        a=(x,y-h); b=(x+9.0,y+2.15-h); c=(x-0.35,y+7.0-h); d=(x-9.35,y+4.85-h)
        p.append(f'<g><title>{day.isoformat()}: activity level {level}/4</title>')
        polygon([d,c,(c[0],c[1]+h),(d[0],d[1]+h)],left[level])
        polygon([b,c,(c[0],c[1]+h),(b[0],b[1]+h)],right[level])
        polygon([a,b,c,d],top[level])
        p.append('</g>')
    if not cells:
        text(24,160,"Contribution calendar unavailable",14,t["text_secondary"])
    text(24,290,"Less",10,t["text_secondary"])
    for i,col in enumerate(top): rect(52+i*14,280,11,11,col,2)
    text(127,290,"More",10,t["text_secondary"])
    text(608,290,"Each tile = one day",10,t["text_secondary"],False,"end")
    text(650,112,"Language footprint",16,bold=True)
    text(650,130,"Code bytes" if metrics.language_unit=="bytes" else "Primary languages by repo",11,t["text_secondary"])
    for i,(name,_,pct) in enumerate(metrics.languages[:6]):
        y=151+i*25
        color=LANGUAGE_COLORS.get(name,"#8b949e")
        text(650,y,name,11)
        text(876,y,f"{pct:.1f}%",11,t["text_secondary"],False,"end")
        rect(650,y+5,226,5,t["bar_bg"],2)
        rect(650,y+5,max(0,min(226,226*pct/100)),5,color,2)
    if not metrics.languages: text(650,161,"No data available",11,t["text_secondary"])
    text(24,326,"GitHub API · Public, non-fork repository language data",10,t["text_secondary"])
    text(876,326,f"Updated {metrics.updated_utc} UTC",10,t["text_secondary"],False,"end")
    return "".join(p)+"</svg>\n"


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
