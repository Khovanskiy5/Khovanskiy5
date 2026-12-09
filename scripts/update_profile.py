"""Обновляет профиль: шапку-терминал с `up N days` и список свежих заметок из ленты сайта.

Запуск: python3 scripts/update_profile.py
Только стандартная библиотека — в workflow ничего не ставим.
"""

from __future__ import annotations

import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
ASSETS_PATH = ROOT / "assets"

FEED_URL = "https://khovanskiy.ru/feed.xml"
ATOM = {"atom": "http://www.w3.org/2005/Atom"}
NOTES_LIMIT = 5
NOTES_START = "<!-- notes:start -->"
NOTES_END = "<!-- notes:end -->"

# Начало карьеры — тот же отсчёт, что в строке статуса сайта
CAREER_START = date(2011, 10, 1)

# Цвета из токенов сайта: тёмная тема и светлая. В светлой, как на сайте, полоса сверху тёмная,
# а «лист» под ней светлый
THEMES = {
    "dark": {
        "window": "#121419",
        "bar": "#0b0c0f",
        "border": "#2a2e37",
        "title": "#98a0ad",
        "text": "#e9ebef",
        "muted": "#98a0ad",
        "host": "#c9ccd2",
        "arrow": "#5fd38d",
        "path": "#8fb8ff",
        "sign": "#ff6a5c",
        "link": "#74aefc",
    },
    "light": {
        "window": "#ffffff",
        "bar": "#1b1e24",
        "border": "#d0d7de",
        "title": "#c9ccd2",
        "text": "#121418",
        "muted": "#5f6672",
        "host": "#5f6672",
        "arrow": "#007e45",
        "path": "#0b5fc4",
        "sign": "#e3241c",
        "link": "#0b5fc4",
    },
}


def uptime_days(today: date) -> int:
    """Дни с начала карьеры."""
    return (today - CAREER_START).days


def prompt(command: str, c: dict[str, str]) -> str:
    """Строка приглашения как в шапке сайта: ➜ khovanskiy@ru:~$ команда."""
    return (
        f'<tspan fill="{c["arrow"]}">➜</tspan> '
        f'<tspan fill="{c["text"]}" font-weight="700">khovanskiy</tspan>'
        f'<tspan fill="{c["host"]}">@ru</tspan>'
        f'<tspan fill="{c["path"]}">:~</tspan>'
        f'<tspan fill="{c["sign"]}">$</tspan> '
        f'<tspan fill="{c["text"]}">{escape(command)}</tspan>'
    )


def output(text: str, color: str) -> str:
    return f'<tspan fill="{color}">{escape(text)}</tspan>'


def render_terminal(today: date, theme: str) -> str:
    """Собирает SVG окна терминала; строки появляются по очереди, курсор мигает."""
    c = THEMES[theme]
    days = uptime_days(today)
    lines = [
        prompt("whoami", c),
        output("Александр Хованский · технический директор · Москва", c["text"]),
        prompt("cat motto.txt", c),
        output("Делаю так, чтобы большие системы не падали", c["link"]),
        prompt("uptime", c),
        output(f"up {days} days · простой госсервисов: 3500 → 73 минуты в год", c["muted"]),
        prompt("", c) + '<tspan class="cursor">█</tspan>',
    ]
    width, line_height, top, left = 720, 30, 84, 28
    height = top + line_height * (len(lines) - 1) + 40

    rows = []
    for index, content in enumerate(lines):
        y = top + index * line_height
        delay = 0.25 + index * 0.35
        rows.append(f'<text class="line" x="{left}" y="{y}" style="animation-delay:{delay:.2f}s">{content}</text>')

    # Курсор мигает после того, как появилась последняя строка
    cursor_delay = 0.25 + (len(lines) - 1) * 0.35

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">
  <title id="title">khovanskiy@ru: Александр Хованский, технический директор. Делаю так, чтобы большие системы не падали.</title>
  <style>
    text {{ font-family: "SF Mono", Menlo, Consolas, "Liberation Mono", "DejaVu Sans Mono", monospace; font-size: 16px; }}
    .line {{ opacity: 0; animation: show 0.01s forwards; }}
    .cursor {{ fill: {c["text"]}; animation: blink 1.1s step-end infinite {cursor_delay:.2f}s; }}
    @keyframes show {{ to {{ opacity: 1; }} }}
    @keyframes blink {{ 50% {{ fill-opacity: 0; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .line, .cursor {{ animation: none; opacity: 1; }}
    }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="{c["window"]}" stroke="{c["border"]}"/>
  <path d="M12.5 0.5h{width - 25}a12 12 0 0 1 12 12v27.5h-{width - 1}v-27.5a12 12 0 0 1 12-12z" fill="{c["bar"]}"/>
  <line x1="0.5" y1="40.5" x2="{width - 0.5}" y2="40.5" stroke="{c["border"]}"/>
  <circle cx="24" cy="20.5" r="6" fill="#ff5f57"/>
  <circle cx="44" cy="20.5" r="6" fill="#febc2e"/>
  <circle cx="64" cy="20.5" r="6" fill="#28c840"/>
  <text x="{width / 2}" y="25.5" text-anchor="middle" fill="{c["title"]}" font-size="13">khovanskiy@ru: ~</text>
  {chr(10).join("  " + row for row in rows).lstrip()}
</svg>
"""


def fetch_notes(limit: int) -> list[tuple[str, str, date]] | None:
    """Последние заметки из Atom-ленты; None — лента недоступна, список не трогаем."""
    request = urllib.request.Request(FEED_URL, headers={"User-Agent": "profile-readme-updater"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            root = ET.fromstring(response.read())
    except Exception as error:  # noqa: BLE001 — любая ошибка сети или разбора означает «оставить как было»
        print(f"лента недоступна: {error}", file=sys.stderr)
        return None

    notes = []
    for entry in root.findall("atom:entry", ATOM)[:limit]:
        title = entry.findtext("atom:title", default="", namespaces=ATOM).strip()
        link = entry.find("atom:link[@rel='alternate']", ATOM)
        published = entry.findtext("atom:published", default="", namespaces=ATOM)
        if not title or link is None or not published:
            continue
        notes.append((title, link.get("href", ""), datetime.fromisoformat(published).date()))
    return notes or None


def render_notes(notes: list[tuple[str, str, date]]) -> str:
    rows = [f"- [{title}]({url}) · {published:%d.%m.%Y}" for title, url, published in notes]
    return "\n".join(rows)


def replace_notes(readme: str, notes_markdown: str) -> str:
    pattern = re.compile(re.escape(NOTES_START) + r".*?" + re.escape(NOTES_END), re.DOTALL)
    return pattern.sub(f"{NOTES_START}\n{notes_markdown}\n{NOTES_END}", readme)


def main() -> None:
    today = datetime.now(timezone.utc).date()
    ASSETS_PATH.mkdir(exist_ok=True)
    for theme in THEMES:
        (ASSETS_PATH / f"terminal-{theme}.svg").write_text(render_terminal(today, theme), encoding="utf-8")

    notes = fetch_notes(NOTES_LIMIT)
    if notes is not None:
        readme = README_PATH.read_text(encoding="utf-8")
        README_PATH.write_text(replace_notes(readme, render_notes(notes)), encoding="utf-8")


if __name__ == "__main__":
    main()
