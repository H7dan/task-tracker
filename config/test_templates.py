"""Conventions every template follows (step 3.2): scripts only from static files, loaded with
defer, and one date format for the whole site."""

import datetime
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.utils import formats, timezone

# The project's own templates; installed packages under .venv are not ours to check.
TEMPLATES = sorted(
    path
    for path in Path(settings.BASE_DIR).glob("**/templates/**/*.html")
    if ".venv" not in path.parts
)
SCRIPT_TAG = re.compile(r"<script\b[^>]*>")
# An attribute such as onclick= inside a tag; text such as "one=" outside tags does not match.
EVENT_HANDLER = re.compile(r"<[^>]*\son[a-z]+\s*=", re.IGNORECASE)


def template_id(path):
    return path.relative_to(settings.BASE_DIR).as_posix()


@pytest.mark.parametrize("path", TEMPLATES, ids=template_id)
def test_template_has_no_inline_scripts(path):
    # Code only in static/js keeps a strict Content-Security-Policy possible (Phase 5).
    text = path.read_text(encoding="utf-8")

    for tag in SCRIPT_TAG.findall(text):
        assert "src=" in tag, f"inline <script> in {template_id(path)}"
    assert not EVENT_HANDLER.search(text), f"inline event handler in {template_id(path)}"


@pytest.mark.parametrize("path", TEMPLATES, ids=template_id)
def test_template_loads_scripts_with_defer(path):
    # Deferred scripts run in document order once the page is parsed, so every script finds
    # the elements it needs. theme.js runs at once, so the theme is set before the first paint.
    for tag in SCRIPT_TAG.findall(path.read_text(encoding="utf-8")):
        assert "defer" in tag or "js/theme.js" in tag, f"{tag} in {template_id(path)}"


def test_dates_use_one_site_format():
    moment = timezone.make_aware(datetime.datetime(2026, 12, 17, 9, 5))

    assert formats.date_format(moment.date()) == "2026-12-17"
    assert formats.date_format(moment, "DATETIME_FORMAT") == "2026-12-17 09:05"
