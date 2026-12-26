"""Paint 52 weeks of public GitHub calendar data into mirrored butterfly wings."""
from bisect import bisect_right
from datetime import date, timedelta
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


# Follow the wing edge clockwise from the top to the tail.
EDGE = [(17,-14),(47,-71),(111,-119),(182,-145),(249,-149),
        (238,-91),(210,-42),(165,-13),(113,3)]
TAIL = [(113,3),(161,31),(145,79),(104,113),(48,132),(13,62)]
COLORS = ['#29354d','#514b96','#795dd6','#408beb','#1ac3cd','#4ce4ac','#ffd374']


def color(n):
    return COLORS[bisect_right([1, 5, 15, 30, 60, 120], n)]


def render(weeks, end, dark):
    bg, ink, muted = ('#0d1423','#f3f7ff','#adbed9') if dark else ('#f4f7fd','#132341','#475b79')
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 350" width="1000" height="350" font-family="DejaVu Sans, sans-serif">',
           f'<title>{sum(weeks):,} GitHub contributions in 52 weeks through {end}</title>',
           f'<rect width="1000" height="350" rx="22" fill="{bg}"/>',
           '<defs><g id="wing" stroke="#121d33" stroke-linejoin="round" stroke-width="4">']
    index = 0
    for edge in (EDGE, TAIL):
        for a, b in zip(edge, edge[1:]):
            def point(p, t):
                return (7 + (p[0]-7)*t, p[1]*t)
            for lo, hi in zip([.07,.43,.68,.87],[.43,.68,.87,1]):
                points = [point(a,lo),point(a,hi),point(b,hi),point(b,lo)]
                coords = ' '.join(f'{x:.1f},{y:.1f}' for x,y in points)
                week = (index % 4) * 13 + index // 4
                n = weeks[week]
                out.append(f'<polygon points="{coords}" fill="{color(n)}"><title>Week {week+1} · {n} contributions</title></polygon>')
                index += 1
    out.extend(['</g></defs>', '<g transform="translate(285 184)">',
                '<use href="#wing"/><use href="#wing" transform="scale(-1 1)"/>',
                f'<path d="M0 -32 Q6 -66 36 -91 M0 -32 Q-6 -66 -36 -91" fill="none" stroke="{muted}" stroke-width="3"/>',
                f'<ellipse rx="7" ry="52" cy="11" fill="{ink}"/><circle cy="-38" r="9" fill="{ink}"/></g>'])

    def text(x,y,size,value,fill=muted,weight=400):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}">{value}</text>')

    text(590,70,17,'GITHUB  /  52 WEEKS',muted,700)
    text(586,142,68,f'{sum(weeks):,}',ink,700)
    text(590,175,22,'contributions')
    for i,n in enumerate(weeks):
        h = max(3, 67*n/max(1,max(weeks)))
        out.append(f'<rect x="{590+i*7}" y="{258-h:.1f}" width="5" height="{h:.1f}" rx="2" fill="{color(n)}"/>')
    text(590,294,15,'Less')
    for i,c in enumerate(COLORS):
        out.append(f'<rect x="{638+i*22}" y="281" width="17" height="14" rx="3" fill="{c}"/>')
    text(800,294,15,'More')
    return '\n'.join(out+['</svg>',''])


if __name__ == '__main__':
    request = Request('https://github.com/users/gnshx/contributions', headers={'Accept-Language':'en-US'})
    with urlopen(request, timeout=30) as response:
        weeks, end = weekly_counts(response.read().decode())
    for theme in ('dark','light'):
        Path(f'assets/activity-{theme}.svg').write_text(render(weeks,end,theme=='dark'))
