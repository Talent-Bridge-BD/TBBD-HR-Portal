import re
from pathlib import Path

from fastapi.testclient import TestClient

import main


client = TestClient(main.app)

EXPECTED_BUNDLE_LABELS = (
    "Candidate Sign In",
    "New Candidate Registration",
    "Employer Access Request",
    "Staff & Administrator Sign In",
    "Sign in with Microsoft",
)


def assert_workplace_hub(response):
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert '<div id="root"></div>' in response.text
    assert "<title>TBBD Workplace Hub</title>" in response.text

    scripts = re.findall(
        r'<script[^>]+src="([^"]+[.]js)"',
        response.text,
    )
    assert scripts, "The React app shell must reference a JavaScript bundle."

    dist_dir = Path(main.DIST_DIR).resolve()

    for src in scripts:
        asset = (dist_dir / src.lstrip("/")).resolve()
        assert asset.is_relative_to(dist_dir), "Bundle path escapes the frontend dist directory."
        assert asset.is_file(), f"Referenced JavaScript bundle is missing: {asset}"

        bundle = asset.read_text(encoding="utf-8", errors="replace")

        for label in EXPECTED_BUNDLE_LABELS:
            assert label in bundle, f"Workplace Hub bundle is missing: {label}"

        assert "talent-bridge-bd-logo-" in bundle, (
            "Workplace Hub bundle is missing the hashed Talent Bridge logo asset reference."
        )


def test_public_homepage_serves_workplace_hub():
    response = client.get("/")
    assert_workplace_hub(response)


def test_workplace_hub_html_route_serves_landing_page():
    response = client.get("/workplace-hub.html")
    assert_workplace_hub(response)
