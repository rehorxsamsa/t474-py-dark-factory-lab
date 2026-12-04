"""Renders the Docker container diagram of the factory as inline SVG.

The tutorial keeps a Mermaid `flowchart` of the containers (readable on GitHub); the HTML
gets this hand-laid-out SVG instead, so it needs no Mermaid from a CDN. `check()` keeps
both in step with docker-compose.yml: every service there must be drawn here and named
in the Mermaid source, otherwise the build fails.
"""

import html
import re
from dataclasses import dataclass
from pathlib import Path

W, H = 200, 84  # box size
COLS = (40, 280, 520, 760, 1000)
ROWS = (150, 290, 430, 570)
WIDTH, HEIGHT = 1240, 800
BOUNDARY = ROWS[0] + H // 2  # public network above, backend below


@dataclass(frozen=True, slots=True)
class Node:
    service: str
    col: int
    row: int
    port: str
    role: str
    note: str
    hardened: bool = False

    @property
    def x(self) -> int:
        return COLS[self.col]

    @property
    def y(self) -> int:
        return ROWS[self.row]


NODES = (
    Node("factory", 0, 0, ":8080", "Django, orchestrátor, API", "dashboard a stavový automat"),
    Node("adminer", 1, 0, ":8081", "správa databáze", "jen pro člověka"),
    Node("gitea", 2, 0, ":3000", "Git server, PR, Actions", "vol. gitea-data"),
    Node("egress", 4, 0, "3128", "CONNECT proxy", "allowlist api.anthropic.com", True),
    Node("redis", 0, 1, "", "broker Celery, zámky", "fronta kroků běhu"),
    Node("db", 1, 1, "", "PostgreSQL 18", "vol. db18-data"),
    Node("ci", 3, 1, "", "Actions runner (host)", "bez Docker socketu", True),
    Node("worker", 1, 2, "", "Celery: kroky běhu", "role agentů, brány, PR"),
    Node("agent-runner", 3, 2, "", "Claude Agent SDK (B)", "API klíč, bez shellu", True),
    Node("target-shop", 0, 3, "", "zdroj e-shopu a testy", "chyby záměrně"),
    Node("staging", 1, 3, "", "build e-shopu, holdout", "sloty 8000–8002, řízení 9000", True),
    Node(
        "agent-sandbox",
        2,
        3,
        "",
        "pracovní kopie, nástroje (A)",
        "vol. sandbox-work, bez klíče",
        True,
    ),
    Node("gitea-init", 3, 3, "", "jednorázově zakládá Gitea", "repo, robot, token"),
)


def _node(service: str) -> Node:
    return next(n for n in NODES if n.service == service)


def _anchor(service: str, side: str, shift: int = 0) -> tuple[int, int]:
    n = _node(service)
    match side:
        case "top":
            return n.x + W // 2 + shift, n.y
        case "bottom":
            return n.x + W // 2 + shift, n.y + H
        case "left":
            return n.x, n.y + H // 2 + shift
        case _:
            return n.x + W, n.y + H // 2 + shift


# Edges: (polyline points, label, label position, dashed)
Point = tuple[int, int]
EDGES: tuple[tuple[tuple[Point, ...], str, Point, bool], ...] = (
    ((_anchor("factory", "bottom"), _anchor("redis", "top")), "úlohy", (148, 262), False),
    ((_anchor("factory", "bottom", 60), _anchor("db", "left", -20)), "SQL", (232, 268), False),
    ((_anchor("adminer", "bottom"), _anchor("db", "top")), "SQL", (388, 262), False),
    ((_anchor("worker", "top"), _anchor("db", "bottom")), "SQL", (388, 404), False),
    ((_anchor("worker", "left", -20), _anchor("redis", "bottom", 40)), "úlohy", (150, 404), False),
    (
        (_anchor("worker", "right", -20), _anchor("agent-runner", "left", -20)),
        "POST /run",
        (630, 444),
        False,
    ),
    (
        (_anchor("worker", "bottom"), _anchor("staging", "top")),
        "deploy, holdout",
        (388, 546),
        False,
    ),
    (
        (_anchor("worker", "right", 25), _anchor("agent-sandbox", "top", -60)),
        "exec",
        (538, 492),
        False,
    ),
    ((_anchor("worker", "top", 80), _anchor("gitea", "bottom", -60)), "PR", (494, 300), False),
    (
        (_anchor("agent-runner", "bottom", -60), _anchor("agent-sandbox", "right", 0)),
        "testy",
        (778, 560),
        False,
    ),
    ((_anchor("agent-sandbox", "top", 40), (660, 226)), "clone", (668, 370), False),
    ((_anchor("ci", "top", -60), _anchor("gitea", "right", 20)), "úlohy CI", (770, 250), False),
    (
        (_anchor("agent-runner", "right"), (1100, 472), _anchor("egress", "bottom")),
        "HTTPS",
        (1108, 360),
        False,
    ),
    (
        (_anchor("agent-sandbox", "bottom"), (620, 690), (380, 690), _anchor("staging", "bottom")),
        "sandbox-work (ro)",
        (420, 708),
        True,
    ),
    ((_anchor("egress", "top"), (1100, 78)), ":443", (1108, 118), False),
    (((140, 78), _anchor("factory", "top")), "8080", (148, 118), False),
    (((380, 78), _anchor("adminer", "top")), "8081", (388, 118), False),
    (((620, 78), _anchor("gitea", "top")), "3000", (628, 118), False),
)


def _box(n: Node) -> str:
    klass = "dk-box dk-hard" if n.hardened else "dk-box"
    port_x = n.x + W - (30 if n.hardened else 10)
    port = (
        f'<text x="{port_x}" y="{n.y + 22}" text-anchor="end" class="dk-port">{n.port}</text>'
        if n.port
        else ""
    )
    lock = f'<text x="{n.x + W - 8}" y="{n.y + 22}" text-anchor="end" class="dk-lock">🔒</text>'
    return (
        f'<g class="{klass}"><title>{n.service}-t474</title>'
        f'<rect x="{n.x}" y="{n.y}" width="{W}" height="{H}" rx="9"/>'
        f'<text x="{n.x + 12}" y="{n.y + 22}" class="dk-name">{n.service}</text>{port}'
        f'<text x="{n.x + 12}" y="{n.y + 41}" class="dk-cont">{n.service}-t474</text>'
        f'<text x="{n.x + 12}" y="{n.y + 59}" class="dk-role">{html.escape(n.role)}</text>'
        f'<text x="{n.x + 12}" y="{n.y + 76}" class="dk-note">{html.escape(n.note)}</text>'
        f"{lock if n.hardened else ''}</g>"
    )


def _edge(points: tuple[Point, ...], label: str, at: Point, dashed: bool) -> str:
    path = " ".join(f"{x},{y}" for x, y in points)
    klass = "dk-edge dk-dashed" if dashed else "dk-edge"
    text = (
        f'<text x="{at[0]}" y="{at[1]}" class="dk-label">{html.escape(label)}</text>'
        if label
        else ""
    )
    return f'<g class="{klass}"><polyline points="{path}" marker-end="url(#dk-arrow)"/>{text}</g>'


def render() -> str:
    out = [
        f'<svg class="dk" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        'aria-label="Schéma Docker kontejnerů továrny" xmlns="http://www.w3.org/2000/svg">'
        '<defs><marker id="dk-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="dk-head"/>'
        "</marker></defs>",
        # outer world
        '<rect x="40" y="20" width="680" height="58" rx="9" class="dk-world"/>'
        '<text x="56" y="45" class="dk-name">Hostitel</text>'
        '<text x="56" y="66" class="dk-role">prohlížeč, porty jen na 127.0.0.1</text>',
        '<rect x="1000" y="20" width="200" height="58" rx="9" class="dk-world"/>'
        '<text x="1016" y="45" class="dk-name">Internet</text>'
        '<text x="1016" y="66" class="dk-role">api.anthropic.com:443</text>',
        # networks
        f'<rect x="20" y="96" width="1200" height="{BOUNDARY - 96}" class="dk-public"/>'
        '<text x="30" y="114" class="dk-net">síť public</text>',
        f'<rect x="20" y="{BOUNDARY}" width="1200" height="{680 - BOUNDARY}" class="dk-backend"/>'
        '<text x="30" y="672" class="dk-net">síť backend (internal: true, bez cesty ven)</text>',
    ]
    out += [_edge(*edge) for edge in EDGES]
    out += [_box(n) for n in NODES]
    out.append(
        '<g class="dk-legend"><rect x="40" y="730" width="16" height="16" class="dk-public"/>'
        '<text x="64" y="743">na hranici sítí = v obou sítích</text>'
        '<rect x="330" y="730" width="16" height="16" rx="3" class="dk-swatch-hard"/>'
        '<text x="354" y="743">🔒 zpřísněný: read_only, cap_drop ALL, limity</text>'
        '<line x1="730" y1="738" x2="770" y2="738" class="dk-legend-line"/>'
        '<text x="780" y="743">volání (HTTP, SQL, Git)</text>'
        '<line x1="980" y1="738" x2="1020" y2="738" class="dk-legend-line dk-dashed"/>'
        '<text x="1030" y="743">volume / inicializace</text></g>'
    )
    out.append("</svg>")
    return "".join(out)


def compose_services(compose: Path) -> set[str]:
    names = re.findall(r"^\s+container_name:\s*(\S+)-t474\s*$", compose.read_text(), re.MULTILINE)
    return set(names)


def check(compose: Path, mermaid: str) -> None:
    """Fails when the diagram or its Mermaid source misses or adds a compose service."""
    services = compose_services(compose)
    drawn = {n.service for n in NODES}
    if drawn != services:
        raise SystemExit(f"containers.py neodpovídá docker-compose.yml: {sorted(drawn ^ services)}")
    missing = sorted(s for s in services if not re.search(rf"\b{re.escape(s)}\b", mermaid))
    if missing:
        raise SystemExit(f"Mermaid schéma kontejnerů nezná služby: {missing}")
