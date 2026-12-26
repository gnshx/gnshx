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


GRID_X, GRID_Y, PITCH, TILE = 30, 91, 11, 6.5


def snake_route() -> str:
    """Trace the eight horizontal gutters and return outside the grid."""
    left, right = GRID_X, GRID_X + 52 * PITCH
    path = [f"M{left} {GRID_Y}"]
    for lane in range(8):
        end = right if lane % 2 == 0 else left
        path.append(f"H{end}")
        if lane < 7:
            sweep = 1 if lane % 2 == 0 else 0
            path.append(f"a5.5 5.5 0 0 {sweep} 0 {PITCH}")
    path.append(f"h-4 a9 9 0 0 1 -9 -9 V{GRID_Y+9} a9 9 0 0 1 9 -9 Z")
    return " ".join(path)


def render_activity_svg(metrics: ProfileMetrics, theme_name: str) -> str:
    """Render a looping snake over 52 weeks of daily activity."""
    t = THEMES[theme_name]
    dark = theme_name == "dark"
    top = ["#1c2b3c", "#105652", "#159e76", "#3be59a", "#bcff9d"] if dark else t["levels"]
    p = ['<svg xmlns:xlink="http://www.w3.org/1999/xlink" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 226" width="900" height="226" role="img" aria-labelledby="title desc">']
    p.append('<title id="title">GitHub contribution snake and languages</title>')
    p.append(f'<desc id="desc">{metrics.total_contributions:,} contributions in the last year; a purple snake moves across the daily activity grid. Languages are a repository composition metric.</desc>')
    def rect(x,y,w,h,fill,rx=0):
        p.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rx}" fill="{fill}"/>')
    def text(x,y,value,size=12,color=None,bold=False,anchor="start"):
        p.append(f'<text x="{x}" y="{y}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{anchor}" fill="{color or t["text_primary"]}">{html.escape(str(value))}</text>')
    rect(0,0,900,226,t["bg_start"],14)
    p.append(f'<rect x="0.75" y="0.75" width="898.5" height="224.5" rx="14" fill="none" stroke="{t["border"]}"/>')
    text(24,32,"Contribution snake",20,bold=True)
    text(606,31,f"{metrics.total_contributions:,} contributions · 52 weeks",13,t["text_secondary"],False,"end")
    p.append(f'<path d="M24 48 H606 M628 18 V208" stroke="{t["border"]}" fill="none"/>')
    days = sorted(metrics.calendar_days)[-364:]
    if len(days) != 364:
        raise ValueError("Incomplete contribution calendar")
    for index, (day, level) in enumerate(days):
        col, row = divmod(index, 7)
        inset = (PITCH - TILE) / 2
        x, y = GRID_X + PITCH*col + inset, GRID_Y + PITCH*row + inset
        if row == 0 and col % 9 == 0:
            text(x, 74, day.strftime("%b"), 11, t["text_secondary"])
        rect(x, y, TILE, TILE, top[level], 1.4)

    p.append(f'<defs><path id="route" d="{snake_route()}"/></defs>')
    p.append('<style>.still{display:none}@media (prefers-reduced-motion: reduce)'
             '{.snake{display:none}.still{display:inline}}</style>')
    # Overlap the segments so the body stays continuous through the bends.
    for animated in (True, False):
        group = "snake" if animated else "still"
        p.append(f'<g class="{group}">')
        for i in range(34):
            p.append('<g>' if animated else f'<g transform="translate({472-2*i} {GRID_Y+PITCH}) rotate(180)">')
            color = f"rgb({104+4*i},{64+4*i},250)" if dark else f"rgb({157-3*i},{112-3*i},220)"
            radius = 2.15 if i == 33 else 1.7
            p.append(f'<circle r="{radius}" fill="{color}"/>')
            if i == 33:
                eyes = "#241235" if dark else "#ffffff"
                for y in (-0.9, 0.9):
                    p.append(f'<circle cx="0.6" cy="{y}" r="0.55" fill="{eyes}"/>')
            if animated:
                delay = 4.5 + i*0.013
                p.append(f'<animateMotion dur="31s" begin="-{delay:.3f}s" calcMode="paced" rotate="auto" repeatCount="indefinite">'
                         '<mpath xlink:href="#route"/></animateMotion>')
            p.append('</g>')
        p.append('</g>')
    text(28,203,"Less",11,t["text_secondary"])
    for i,col in enumerate(top): rect(60+i*13,194,9,9,col,2)
    text(130,203,"More",11,t["text_secondary"])
    text(606,203,f"{metrics.public_repos} public repos · Updated {metrics.updated_utc} UTC",11,t["text_secondary"],False,"end")
    text(650,31,"Language footprint",16,bold=True)
    text(650,50,"Code bytes" if metrics.language_unit=="bytes" else "Primary languages by repo",11,t["text_secondary"])
    for i,(name,_,pct) in enumerate(metrics.languages[:6]):
        y=73+i*25
        color=LANGUAGE_COLORS.get(name,"#8b949e")
        text(650,y,name,11)
        text(876,y,f"{pct:.1f}%",11,t["text_secondary"],False,"end")
        rect(650,y+5,226,5,t["bar_bg"],2)
        rect(650,y+5,max(0,min(226,226*pct/100)),5,color,2)
    if not metrics.languages: text(650,161,"No data available",11,t["text_secondary"])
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
        out_path = out_dir / f"contribution-snake-{theme}.svg"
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
