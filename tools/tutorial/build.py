"""Builds docs/tutorial.html: one self-contained file from docs/tutorial/*.md.

Chapters come from the Markdown tutorial, quizzes and the glossary from quiz.py,
images are embedded as data URIs. Only the standard library is used, so it runs in
any python:3.13 container:

    docker run --rm -u 1000:1000 -v "$PWD:/w" -w /w python:3.13-slim \\
        python tools/tutorial/build.py [--check]

--check fails (exit 1) when docs/tutorial.html is out of date.
"""

import base64
import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import containers  # noqa: E402
import erd  # noqa: E402
from quiz import GLOSSARY, QUIZ  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CHAPTERS_DIR = ROOT / "docs" / "tutorial"
OUTPUT = ROOT / "docs" / "tutorial.html"

# Images shown after the first paragraph of a chapter: (chapter, file, caption).
FIGURES = {
    "01-uvod": ("docs/architektura-5-urovni-autonomie-Dan-Shapir.png", "Architektura továrny"),
    "06-holdout": ("docs/img/run-holdout-loop.png", "Detail běhu: skrytý scénář selhal"),
    "08-metriky-a-demo": ("docs/img/metrics.png", "Stránka Metriky: srovnání A/B"),
}
HOME_SCREENSHOT = "docs/img/home.png"
# Appendices at the end, without a quiz: (file, section id, menu label, anchor prefix)
APPENDICES = (
    ("priloha-technologie.md", "appendix", "P1", "p1"),
    ("priloha-architektura.md", "appendix-architecture", "P2", "p2"),
)


@dataclass(frozen=True, slots=True)
class Chapter:
    key: str
    number: str
    title: str
    body: str
    headings: tuple[tuple[str, str], ...]


# ---------------------------------------------------------------- Markdown


def slug(text: str) -> str:
    text = re.sub(r"[`*]", "", text.lower())
    text = re.sub(r"[^\w]+", "-", text, flags=re.UNICODE)
    return text.strip("-")


def link_target(url: str) -> str:
    match = re.fullmatch(r"(\d\d)-[\w-]+\.md", url)
    if match:
        return f"#ch-{match.group(1)}"
    if url.startswith("../"):
        return url[3:]
    return url


def inline(text: str) -> str:
    """Inline Markdown: code, bold, links, autolinks. Everything else is escaped."""
    codes: list[str] = []

    def stash(match: re.Match[str]) -> str:
        codes.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    chunk = html.escape(re.sub(r"`([^`]+)`", stash, text), quote=False)
    chunk = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", chunk)
    chunk = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(link_target(m.group(2)))}">{m.group(1)}</a>',
        chunk,
    )
    chunk = re.sub(r"&lt;(https?://[^&]+)&gt;", r'<a href="\1">\1</a>', chunk)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], chunk)


KEYWORDS = {
    "python": r"\b(def|class|return|for|in|if|elif|else|import|from|with|as|not|and|or|"
    r"continue|break|None|True|False|try|except|raise|lambda|yield)\b",
    "bash": r"\b(docker|compose|exec|run|sh|cp|cd|git|curl|python|pytest|mypy|ruff)\b",
    "yaml": r"^\s*-?\s*([\w.-]+):",
}


def highlight(code: str, lang: str) -> str:
    """Tiny highlighter: comments, strings and keywords."""
    token = re.compile(
        r"(?P<comment>#[^\n]*)|(?P<string>\"[^\"\n]*\"|'[^'\n]*')|(?P<other>[^#\"']+|[\"'])"
    )
    out: list[str] = []
    for m in token.finditer(code):
        if m.lastgroup == "comment" and lang in {"python", "bash", "yaml"}:
            out.append(f'<span class="c">{html.escape(m.group())}</span>')
        elif m.lastgroup == "string":
            out.append(f'<span class="s">{html.escape(m.group())}</span>')
        else:
            text = html.escape(m.group(), quote=False)
            pattern = KEYWORDS.get(lang)
            if pattern and lang == "yaml":
                text = re.sub(pattern, r'<span class="k">\g<0></span>', text, flags=re.M)
            elif pattern:
                text = re.sub(pattern, r'<span class="k">\1</span>', text)
            out.append(text)
    return "".join(out)


def parse_list(lines: list[str], start: int) -> tuple[str, int]:
    """A (possibly nested) list starting at `start`; returns HTML and the next index."""
    first = lines[start]
    indent = len(first) - len(first.lstrip())
    ordered = bool(re.match(r"\s*\d+\.\s", first))
    items: list[str] = []
    i = start
    item_re = re.compile(r"(\s*)(?:[-*]|\d+\.)\s+(.*)")
    while i < len(lines):
        m = item_re.match(lines[i])
        if not m or len(m.group(1)) != indent:
            break
        content = inline(m.group(2))
        i += 1
        # continuation lines and nested lists
        while i < len(lines) and lines[i].strip():
            nested = item_re.match(lines[i])
            if nested and len(nested.group(1)) > indent:
                sub, i = parse_list(lines, i)
                content += sub
            elif nested:
                break
            else:
                content += " " + inline(lines[i].strip())
                i += 1
        items.append(f"<li>{content}</li>")
        if i < len(lines) and not lines[i].strip():
            nxt = i + 1
            if nxt < len(lines) and item_re.match(lines[nxt]):
                nm = item_re.match(lines[nxt])
                if nm and len(nm.group(1)) == indent:
                    i = nxt
                    continue
            break
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(items)}</{tag}>", i


def parse_table(lines: list[str], start: int) -> tuple[str, int]:
    def cells(row: str) -> list[str]:
        return [c.strip() for c in row.strip().strip("|").split("|")]

    head = cells(lines[start])
    i = start + 2
    rows: list[list[str]] = []
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        rows.append(cells(lines[i]))
        i += 1
    thead = "".join(f"<th>{inline(c)}</th>" for c in head)
    tbody = "".join(
        "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in rows
    )
    return (
        f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
        f"<tbody>{tbody}</tbody></table></div>",
        i,
    )


def markdown(text: str, chapter: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Returns (title, body HTML, [(anchor, h2 text)])."""
    lines = text.splitlines()
    title = ""
    out: list[str] = []
    headings: list[tuple[str, str]] = []
    paragraph: list[str] = []
    figure_done = chapter not in FIGURES

    def flush() -> None:
        nonlocal figure_done
        if paragraph:
            out.append(f"<p>{inline(' '.join(paragraph))}</p>")
            paragraph.clear()
            if not figure_done:
                out.append(figure(*FIGURES[chapter]))
                figure_done = True

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            lang = line[3:].strip() or "text"
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            source = chr(10).join(code)
            pre = (
                f'<pre data-lang="{html.escape(lang)}"><button class="copy" type="button" '
                f'aria-label="Zkopírovat kód">Kopírovat</button><code>'
                f"{highlight(source, lang)}</code></pre>"
            )
            if lang == "mermaid" and source.lstrip().startswith("erDiagram"):
                out.append(
                    f'<figure class="diagram">{erd.render(source)}<figcaption>Relační schéma '
                    "databáze (najetím myší na sloupec uvidíš poznámku)</figcaption></figure>"
                    f'<details class="source"><summary>Zdroj diagramu (Mermaid)</summary>{pre}'
                    "</details>"
                )
            elif lang == "mermaid" and source.lstrip().startswith("flowchart"):
                containers.check(ROOT / "docker-compose.yml", source)
                out.append(
                    f'<figure class="diagram">{containers.render()}<figcaption>Schéma Docker '
                    "kontejnerů (najetím myší na box uvidíš název kontejneru)</figcaption></figure>"
                    f'<details class="source"><summary>Zdroj diagramu (Mermaid)</summary>{pre}'
                    "</details>"
                )
            else:
                out.append(pre)
            i += 1
        elif line.startswith("# "):
            flush()
            title = re.sub(r"^\d+\.\s*", "", line[2:].strip())
            i += 1
        elif line.startswith("## "):
            flush()
            text_h = line[3:].strip()
            anchor = f"{chapter[:2]}-{slug(text_h)}"
            headings.append((anchor, text_h))
            out.append(f'<h3 id="{anchor}">{inline(text_h)}</h3>')
            i += 1
        elif line.startswith("### "):
            flush()
            out.append(f"<h4>{inline(line[4:].strip())}</h4>")
            i += 1
        elif line.lstrip().startswith("|") and i + 1 < len(lines) and "---" in lines[i + 1]:
            flush()
            table, i = parse_table(lines, i)
            out.append(table)
        elif re.match(r"\s*(?:[-*]|\d+\.)\s", line):
            flush()
            lst, i = parse_list(lines, i)
            out.append(lst)
        elif line.startswith("> "):
            flush()
            out.append(f"<blockquote>{inline(line[2:])}</blockquote>")
            i += 1
        elif not line.strip():
            flush()
            i += 1
        else:
            paragraph.append(line.strip())
            i += 1
    flush()
    return title, "\n".join(out), headings


# ---------------------------------------------------------------- page parts


def data_uri(path: str) -> str:
    data = base64.b64encode((ROOT / path).read_bytes()).decode()
    return f"data:image/png;base64,{data}"


def figure(path: str, caption: str) -> str:
    return (
        f'<figure><img src="{data_uri(path)}" alt="{html.escape(caption)}" loading="lazy">'
        f"<figcaption>{html.escape(caption)}</figcaption></figure>"
    )


def quiz_html(key: str, number: str) -> str:
    items = QUIZ[key]
    qa = "\n".join(
        f'<details class="qa"><summary><span class="qn">{n}</span>{inline(q)}</summary>'
        f'<div class="answer">{inline(a)}</div></details>'
        for n, (q, a) in enumerate(items, 1)
    )
    return (
        f'<section class="quiz" id="quiz-{number}"><div class="box-head">'
        f'<h3>Kvíz ke kapitole {int(number)} <span class="count">{len(items)} otázek</span></h3>'
        f'<button class="toggle-all" type="button">Ukázat všechny odpovědi</button></div>'
        f'<p class="hint">Nejdřív odpověz sám, pak klikni na otázku.</p>{qa}</section>'
    )


def glossary_html(key: str, number: str) -> str:
    items = sorted(GLOSSARY[key], key=lambda t: t[0].lower().lstrip("`"))
    terms = "\n".join(
        f'<details class="term"><summary>{inline(t)}</summary>'
        f'<div class="answer">{inline(d)}</div></details>'
        for t, d in items
    )
    return (
        f'<section class="glossary" id="terms-{number}"><div class="box-head">'
        f"<h3>Slovník pojmů ke kapitole {int(number)} "
        f'<span class="count">{len(items)} pojmů</span></h3>'
        f'<button class="toggle-all" type="button">Ukázat všechna vysvětlení</button></div>'
        f'<p class="hint">Pojmy vysvětlené tak, jak je používá právě tato část továrny.</p>'
        f'<div class="terms">{terms}</div></section>'
    )


def load_chapters() -> list[Chapter]:
    chapters = []
    for path in sorted(CHAPTERS_DIR.glob("[0-9][0-9]-*.md")):
        key = path.stem
        title, body, headings = markdown(path.read_text(encoding="utf-8"), key)
        if key not in QUIZ or key not in GLOSSARY:
            raise SystemExit(f"Chybí kvíz nebo slovník pro {key}.")
        chapters.append(Chapter(key, key[:2], title, body, tuple(headings)))
    return chapters


def intro_html() -> str:
    readme = (CHAPTERS_DIR / "README.md").read_text(encoding="utf-8")
    _, body, _ = markdown(readme.split("## Kapitoly")[0], "00-intro")
    _, rest, _ = markdown("## " + readme.split("## ", 2)[2], "00-intro")
    return (
        '<section class="chapter intro" id="intro"><p class="eyebrow">Dark Factory Lab · Python</p>'
        "<h1>Tutoriál: továrna, která opravuje chyby sama</h1>"
        '<p class="tagline">tt.ke2.cz | t474-py-dark-factory-lab</p>'
        f"{body}"
        f'<figure class="hero"><img src="{data_uri(HOME_SCREENSHOT)}" '
        'alt="Domovská stránka dashboardu: seznam běhů s variantou, stavem, tokeny a cenou">'
        "<figcaption>Domovská stránka dashboardu (<code>http://localhost:8080</code>): "
        "běhy, varianta, stav, tokeny a cena</figcaption></figure>"
        f"{rest}"
        '<div class="how"><h3>Jak s tutoriálem pracovat</h3><ol>'
        "<li>Přečti kapitolu a spusť příklady z „Vyzkoušej si“.</li>"
        "<li>Projdi kvíz: odpověz nahlas nebo na papír, pak rozbal odpověď.</li>"
        "<li>Ve slovníku pojmů si ověř, že rozumíš každému pojmu v kontextu kapitoly.</li>"
        "<li>Hledání vlevo nahoře filtruje menu i otázky a pojmy.</li></ol></div></section>"
    )


def nav_html(chapters: list[Chapter], appendices: list[tuple[str, str, Chapter]]) -> str:
    items = ['<li><a href="#intro" class="lvl1"><span class="num">0</span>Začni zde</a></li>']
    for ch in chapters:
        subs = "".join(
            f'<li><a href="#{anchor}">{html.escape(text)}</a></li>' for anchor, text in ch.headings
        )
        subs += (
            f'<li><a href="#quiz-{ch.number}" class="extra">Kvíz ({len(QUIZ[ch.key])})</a></li>'
            f'<li><a href="#terms-{ch.number}" class="extra">Slovník '
            f"({len(GLOSSARY[ch.key])})</a></li>"
        )
        items.append(
            f'<li><a href="#ch-{ch.number}" class="lvl1"><span class="num">{int(ch.number)}'
            f"</span>{html.escape(ch.title)}</a><ul>{subs}</ul></li>"
        )
    for section_id, label, appendix in appendices:
        subs = "".join(
            f'<li><a href="#{anchor}">{html.escape(text)}</a></li>'
            for anchor, text in appendix.headings
        )
        items.append(
            f'<li><a href="#{section_id}" class="lvl1"><span class="num">{label}</span>'
            f"{html.escape(appendix.title)}</a><ul>{subs}</ul></li>"
        )
    return "\n".join(items)


def load_appendices() -> list[tuple[str, str, Chapter]]:
    """Appendices (technologies, architecture) have no quiz or glossary."""
    appendices = []
    for file_name, section_id, label, prefix in APPENDICES:
        text = (CHAPTERS_DIR / file_name).read_text(encoding="utf-8")
        title, body, headings = markdown(text, prefix)
        title = title.removeprefix("Příloha: ")
        title = title[:1].upper() + title[1:]
        appendices.append(
            (section_id, label, Chapter(prefix, prefix, title, body, tuple(headings)))
        )
    return appendices


def build() -> str:
    chapters = load_chapters()
    total_q = sum(len(v) for v in QUIZ.values())
    total_t = sum(len(v) for v in GLOSSARY.values())
    sections = [intro_html()]
    for ch in chapters:
        sections.append(
            f'<section class="chapter" id="ch-{ch.number}"><p class="eyebrow">Kapitola '
            f"{int(ch.number)}</p><h2>{html.escape(ch.title)}</h2>{ch.body}"
            f"{quiz_html(ch.key, ch.number)}{glossary_html(ch.key, ch.number)}</section>"
        )
    appendices = load_appendices()
    for section_id, label, appendix in appendices:
        sections.append(
            f'<section class="chapter appendix" id="{section_id}"><p class="eyebrow">Příloha '
            f"{label[1:]}</p><h2>{html.escape(appendix.title)}</h2>{appendix.body}</section>"
        )
    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    return (
        template.replace("{{NAV}}", nav_html(chapters, appendices))
        .replace("{{CONTENT}}", "\n".join(sections))
        .replace("{{STATS}}", f"{len(chapters)} kapitol · {total_q} otázek · {total_t} pojmů")
    )


def main() -> int:
    page = build()
    if "--check" in sys.argv:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != page:
            print("docs/tutorial.html není aktuální, spusť tools/tutorial/build.py.")
            return 1
        print("docs/tutorial.html je aktuální.")
        return 0
    OUTPUT.write_text(page, encoding="utf-8")
    print(f"Zapsáno {OUTPUT.relative_to(ROOT)} ({len(page) // 1024} KiB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
