"""Render the weekly mentor digest to HTML + PDF.

HTML is used as the email body (Gmail content-filter bypass — learned from
ai-intel-pipeline) and also as the source for the PDF attachment.
"""
import html as html_lib
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright

TEMPLATE_DIR = Path(__file__).parent / "templates"


def render_html(digest_data: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=True,
    )
    template = env.get_template("digest.html")
    return template.render(
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        **digest_data,
    )


def render_pdf(html_str: str, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html_str, wait_until="load")
        page.pdf(
            path=str(output_path),
            format="A4",
            margin={"top": "0.5in", "right": "0.5in", "bottom": "0.5in", "left": "0.5in"},
            print_background=True,
        )
        browser.close()


def build_email_body(html_digest: str) -> str:
    """Wrap the rendered HTML in a Gmail-safe outer skeleton.

    The template is already self-contained HTML, so we just return it.
    Separate function so callers don't have to know that.
    """
    return html_digest


def escape(s: str) -> str:
    return html_lib.escape(s or "")
