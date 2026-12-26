"""Generate the GitHub profile masthead from the public contribution calendar."""
from datetime import date, timedelta
from math import cos, sin, pi, hypot
from pathlib import Path
import re
from urllib.request import Request, urlopen
def weekly_counts(page):
    cells = dict(re.findall(r'data-date="([\d-]+)"[^>]*? id="([^"]+)"', page))
    tips = dict(re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>\s*(No|[\d,]+) contributions? on ', page))
    end = date.fromisoformat(max(cells))
    days = []
    for offset in reversed(range(364)):
        key = (end - timedelta(days=offset)).isoformat()
        count = tips[cells[key]]
        days.append(0 if count == "No" else int(count.replace(",", "")))
    return [sum(days[i:i+7]) for i in range(0, 364, 7)], end


def knot():
    """Project a trefoil tube with depth-sorted cross sections."""
    def center(t):
        return (sin(t) + 2*sin(2*t), cos(t) - 2*cos(2*t), -sin(3*t))

    rings = []
    for i in range(216):
        t = i * 2*pi / 216
        x, y, z = center(t)
        dx, dy = cos(t) + 4*cos(2*t), -sin(t) + 4*sin(2*t)
        tilt = -3*cos(3*t) / hypot(dx, dy, 3*cos(3*t))
        u, v = dx/hypot(dx, dy), dy/hypot(dx, dy)
        points = []
        for j in range(32):
            a = j*pi/16
            px = 910 + 47*x + 28*(u*tilt*sin(a) - v*cos(a))
            py = 188 + 42*y + 28*(v*tilt*sin(a) + u*cos(a))
            points.append(f'{px:.1f},{py:.1f}')
        color = f'rgb({int(92+50*z)},{int(202+50*z)},{int(175+33*z)})'
        rings.append((z, f'<polygon points="{" ".join(points)}" stroke="{color}"/>'))
    return '\n'.join(ring for _, ring in sorted(rings))


def render(weeks, end):
    bars = []
    for i, count in enumerate(weeks):
        h = max(3, round(41*count/max(1, max(weeks))))
        fill = '#67ffca' if count else '#34454d'
        bars.append(f'<rect x="{385+i*14}" y="{399-h}" width="9" height="{h}" fill="{fill}"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="430" viewBox="0 0 1160 430">
<title>Nukala Devi Sai Ganesh · {sum(weeks):,} GitHub contributions in 52 weeks through {end}</title>
<defs>
  <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
    <circle cx="1" cy="1" r="1" fill="#29413e"/>
  </pattern>
  <radialGradient id="glow">
    <stop stop-color="#113c34"/><stop offset="1" stop-color="#090e13"/>
  </radialGradient>
</defs>
<rect width="1160" height="430" rx="20" fill="#090e13"/>
<ellipse cx="910" cy="169" rx="247" ry="165" fill="url(#glow)"/>
<rect x="680" y="18" width="460" height="300" fill="url(#grid)"/>
<path d="M714 53v-15h15 M1091 38h15v15 M714 281v15h15 M1091 296h15v-15" stroke="#5b897e" fill="none" stroke-width="2"/>
<g fill="#09201f" stroke-width="1.45">
{knot()}
</g>
<g font-family="DejaVu Sans Mono, monospace" fill="#65fac6">
  <text x="48" y="64" font-size="23" font-weight="bold">gnshx@github ~ $ <tspan fill="#c1ced6">whoami</tspan></text>
  <rect x="377" y="46" width="12" height="22"/>
  <text x="44" y="147" font-family="DejaVu Sans, sans-serif" font-size="49" font-weight="bold" letter-spacing="-1.8" fill="#f1f7f9">Nukala Devi Sai Ganesh</text>
  <text x="48" y="206" font-size="25">Distributed systems / ML infrastructure</text>
  <text x="48" y="263" font-size="21" fill="#aabcc7">IIT Bhilai  ·  CSE  ·  Class of 2027</text>
  <path d="M48 332H1112" stroke="#28343c" stroke-width="2"/>
  <text x="48" y="391" font-size="26" font-weight="bold">{sum(weeks):,}</text>
  <text x="151" y="390" font-size="17" fill="#b1c4cc">contributions / 52w</text>
</g>
{''.join(bars)}
</svg>
'''


if __name__ == '__main__':
    request = Request('https://github.com/users/gnshx/contributions', headers={'Accept-Language': 'en-US'})
    with urlopen(request, timeout=30) as response:
        weeks, end = weekly_counts(response.read().decode())
    Path('assets/profile.svg').write_text(render(weeks, end))
