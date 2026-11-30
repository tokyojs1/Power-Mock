from __future__ import annotations

import html
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parent / "static"


def render_dashboard_html(version: str = "1.0.0") -> str:
    template = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return template.replace("__VERSION__", html.escape(version))
