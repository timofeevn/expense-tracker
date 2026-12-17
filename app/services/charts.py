"""Круговая диаграмма расходов в формате SVG без внешних библиотек."""

import math
from html import escape

from app.schemas.finance import CategoryTotal

PALETTE = [
    "#4e79a7",
    "#f28e2b",
    "#e15759",
    "#76b7b2",
    "#59a14f",
    "#edc948",
    "#b07aa1",
    "#ff9da7",
    "#9c755f",
    "#bab0ac",
]


def pie_svg(items: list[CategoryTotal], title: str = "Расходы по категориям") -> str:
    """Возвращает SVG-диаграмму с легендой. Нет данных: подпись «Нет данных»."""
    width, height, cx, cy, radius = 520, 320, 150, 170, 120
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">',
        f'<text x="10" y="24" font-size="16" font-weight="bold">{escape(title)}</text>',
    ]
    total = sum(float(i.total) for i in items)
    if total <= 0:
        parts.append(f'<text x="{cx}" y="{cy}" text-anchor="middle">Нет данных</text>')
        parts.append("</svg>")
        return "".join(parts)

    angle = -math.pi / 2
    for index, item in enumerate(items):
        color = PALETTE[index % len(PALETTE)]
        fraction = float(item.total) / total
        if fraction >= 0.9999:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}"/>')
        else:
            end = angle + fraction * 2 * math.pi
            x1, y1 = cx + radius * math.cos(angle), cy + radius * math.sin(angle)
            x2, y2 = cx + radius * math.cos(end), cy + radius * math.sin(end)
            large = 1 if fraction > 0.5 else 0
            parts.append(
                f'<path d="M{cx},{cy} L{x1:.2f},{y1:.2f} '
                f'A{radius},{radius} 0 {large} 1 {x2:.2f},{y2:.2f} Z" fill="{color}"/>'
            )
            angle = end
        ly = 60 + index * 24
        parts.append(
            f'<rect x="300" y="{ly - 12}" width="14" height="14" fill="{color}"/>'
        )
        parts.append(
            f'<text x="322" y="{ly}" font-size="13">'
            f"{escape(item.category)}: {item.total} ({item.share_percent}%)</text>"
        )
    parts.append("</svg>")
    return "".join(parts)
