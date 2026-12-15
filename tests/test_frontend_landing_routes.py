from fastapi.testclient import TestClient

import main


client = TestClient(main.app)


def assert_approved_sign_in_landing_page(response):
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert '<div id="root"></div>' in response.text
    assert "/assets/" in response.text
    assert 'type="module"' in response.text


def test_public_homepage_serves_approved_sign_in_landing_page():
    response = client.get("/")
    assert_approved_sign_in_landing_page(response)


def test_workplace_hub_html_route_serves_approved_sign_in_landing_page():
    response = client.get("/workplace-hub.html")
    assert_approved_sign_in_landing_page(response)
