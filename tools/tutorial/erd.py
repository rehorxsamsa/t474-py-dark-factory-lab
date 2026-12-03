"""Renders a Mermaid `erDiagram` as inline SVG, so the tutorial needs no Mermaid from a CDN.

Supports what docs/tutorial uses: entities with `type name [PK|FK] ["comment"]` columns and
relations like `a ||--o{ b : "label"`. Layout: entities left to right in the order they are
defined; the last entity goes under the one before it (Ticket → Run → Step ↓ AgentCall).
"""

import html
import re
from dataclasses import dataclass

BOX_W = 290
HEAD_H = 36
ROW_H = 21
GAP_X = 70
GAP_Y = 56
PAD = 12


@dataclass(frozen=True, slots=True)
class Column:
    type: str
    name: str
    key: str
    comment: str


@dataclass(frozen=True, slots=True)
class Relation:
    left: str
    left_card: str
    right_card: str
    right: str
    label: str


ENTITY_RE = re.compile(r"^\s*(\w+)\s*\{\s*$")
COLUMN_RE = re.compile(r'^\s*(\S+)\s+(\w+)(?:\s+(PK|FK))?(?:\s+"([^"]*)")?\s*$')
RELATION_RE = re.compile(r'^\s*(\w+)\s+([|}o]{2})--([|{o]{2})\s+(\w+)\s*:\s*"?([^"]*)"?\s*$')


def parse(source: str) -> tuple[dict[str, list[Column]], list[Relation]]:
    entities: dict[str, list[Column]] = {}
    relations: list[Relation] = []
    current: str | None = None
    for line in source.splitlines():
        if current is not None:
            if line.strip() == "}":
                current = None
            elif m := COLUMN_RE.match(line):
                entities[current].append(Column(m[1], m[2], m[3] or "", m[4] or ""))
            continue
        if m := ENTITY_RE.match(line):
            current = m[1]
            entities[current] = []
        elif m := RELATION_RE.match(line):
            relations.append(Relation(m[1], m[2], m[3], m[4], m[5]))
    return entities, relations


def _layout(entities: dict[str, list[Column]]) -> dict[str, tuple[float, float, float]]:
    """x, y, height of every box."""
    boxes: dict[str, tuple[float, float, float]] = {}
    names = list(entities)
    for n, name in enumerate(names):
        height = HEAD_H + ROW_H * len(entities[name]) + 8
        if n == len(names) - 1 and n >= 3:
            px, py, ph = boxes[names[n - 1]]
            boxes[name] = (px, py + ph + GAP_Y, height)
        else:
            boxes[name] = (PAD + n * (BOX_W + GAP_X), PAD, height)
    return boxes


def _end(x: float, y: float, card: str, direction: str) -> str:
    """Crow's foot marker at (x, y) for a line leaving in `direction` (right/left/down/up)."""
    dx, dy = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}[direction]
    px, py = -dy, dx  # perpendicular
    parts: list[str] = []

    def tick(d: float) -> None:
        cx, cy = x + dx * d, y + dy * d
        parts.append(
            f'<line x1="{cx + px * 7}" y1="{cy + py * 7}" x2="{cx - px * 7}" y2="{cy - py * 7}"/>'
        )

    many = "{" in card or "}" in card
    optional = "o" in card
    if many:
        tip_x, tip_y = x + dx * 14, y + dy * 14
        for s in (-8, 0, 8):
            parts.append(f'<line x1="{tip_x}" y1="{tip_y}" x2="{x + px * s}" y2="{y + py * s}"/>')
    else:
        tick(8)
    if optional:
        cx, cy = x + dx * 24, y + dy * 24
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="5" class="erd-hole"/>')
    else:
        tick(18 if many else 14)
    return "".join(parts)


def render(source: str) -> str:
    entities, relations = parse(source)
    boxes = _layout(entities)
    width = max(x + BOX_W for x, _, _ in boxes.values()) + PAD
    height = max(y + h for _, y, h in boxes.values()) + PAD
    out: list[str] = [
        f'<svg class="erd" viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Relační schéma databáze továrny" xmlns="http://www.w3.org/2000/svg">'
    ]
    for rel in relations:
        lx, ly, lh = boxes[rel.left]
        rx, ry, _ = boxes[rel.right]
        if abs(lx - rx) < 1:  # stacked: vertical line
            x = lx + BOX_W / 2
            y1, y2 = ly + lh, ry
            out.append(f'<g class="erd-rel"><line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}"/>')
            out.append(_end(x, y1, rel.left_card, "down") + _end(x, y2, rel.right_card, "up"))
            out.append(
                f'<text x="{x + 12}" y="{(y1 + y2) / 2 + 4}" class="erd-label">'
                f"{html.escape(rel.label)}</text></g>"
            )
        else:
            y = ly + HEAD_H + ROW_H * 0.5 + 4
            x1, x2 = lx + BOX_W, rx
            out.append(f'<g class="erd-rel"><line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}"/>')
            out.append(_end(x1, y, rel.left_card, "right") + _end(x2, y, rel.right_card, "left"))
            out.append(
                f'<text x="{(x1 + x2) / 2}" y="{y - 12}" text-anchor="middle" '
                f'class="erd-label">{html.escape(rel.label.split(" ")[0])}</text></g>'
            )
    for name, columns in entities.items():
        x, y, h = boxes[name]
        out.append(
            f'<g class="erd-box"><rect x="{x}" y="{y}" width="{BOX_W}" height="{h}" rx="9" '
            f'class="erd-body"/><path d="M{x} {y + 9}a9 9 0 0 1 9 -9h{BOX_W - 18}a9 9 0 0 1 9 9'
            f'v{HEAD_H - 9}h-{BOX_W}z" class="erd-head"/>'
            f'<text x="{x + 14}" y="{y + 24}" class="erd-title">{html.escape(name)}</text>'
        )
        for n, col in enumerate(columns):
            cy = y + HEAD_H + ROW_H * n + 15
            badge = ""
            if col.key:
                badge = (
                    f'<rect x="{x + 10}" y="{cy - 11}" width="22" height="14" rx="3" '
                    f'class="erd-{col.key.lower()}"/><text x="{x + 21}" y="{cy}" '
                    f'text-anchor="middle" class="erd-key">{col.key}</text>'
                )
            tip = f"<title>{html.escape(col.comment)}</title>" if col.comment else ""
            out.append(
                f'<g>{tip}{badge}<text x="{x + 40}" y="{cy}" class="erd-col'
                f'{" erd-strong" if col.key else ""}">{html.escape(col.name)}</text>'
                f'<text x="{x + BOX_W - 12}" y="{cy}" text-anchor="end" class="erd-type">'
                f"{html.escape(col.type)}</text></g>"
            )
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)
