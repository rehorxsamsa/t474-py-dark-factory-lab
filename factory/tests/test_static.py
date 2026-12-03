"""The dashboard must work offline: libraries are served locally, never from a CDN."""

import base64
import hashlib
import re
from pathlib import Path

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db

TEMPLATES = Path(__file__).resolve().parent.parent / "web" / "templates"
VENDOR = Path(__file__).resolve().parent.parent / "web" / "static" / "vendor"


def test_templates_do_not_load_anything_from_a_cdn() -> None:
    for template in TEMPLATES.rglob("*.html"):
        assert not re.search(r"""(src|href)="https?://""", template.read_text()), template


def test_integrity_hashes_match_the_vendored_files() -> None:
    pattern = re.compile(r"""static 'vendor/([^']+)' %}" integrity="sha384-([^"]+)\"""")
    found = {
        name: digest
        for template in TEMPLATES.rglob("*.html")
        for name, digest in pattern.findall(template.read_text())
    }
    assert len(found) == 3
    for name, digest in found.items():
        actual = base64.b64encode(hashlib.sha384((VENDOR / name).read_bytes()).digest()).decode()
        assert actual == digest, name


@pytest.mark.parametrize(
    "name", ["bootstrap-5.3.9.min.css", "htmx-2.0.11.min.js", "chart-4.6.2.umd.min.js"]
)
def test_vendored_library_is_served(client: Client, name: str) -> None:
    response = client.get(f"/static/vendor/{name}")

    assert response.status_code == 200


def test_metrics_page_uses_local_chart_js(client: Client) -> None:
    body = client.get("/metrics").content.decode()

    assert "/static/vendor/chart-4.6.2.umd.min.js" in body
    assert "/static/vendor/htmx-2.0.11.min.js" in body
