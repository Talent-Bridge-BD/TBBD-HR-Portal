from pathlib import Path

from fastapi.testclient import TestClient

import main


def test_resolve_frontend_dist_prefers_docker_build(tmp_path):
    docker_dist = tmp_path / "dist"
    local_dist = tmp_path / "frontend" / "dist"
    docker_dist.mkdir()
    local_dist.mkdir(parents=True)
    (docker_dist / "index.html").write_text("docker build", encoding="utf-8")
    (local_dist / "index.html").write_text("local build", encoding="utf-8")

    assert main.resolve_frontend_dist_dir(tmp_path) == docker_dist


def test_resolve_frontend_dist_falls_back_to_local_build(tmp_path):
    local_dist = tmp_path / "frontend" / "dist"
    local_dist.mkdir(parents=True)
    (local_dist / "index.html").write_text("local build", encoding="utf-8")

    assert main.resolve_frontend_dist_dir(tmp_path) == local_dist


def test_html_routes_serve_files_from_selected_dist_dir(tmp_path, monkeypatch):
    pages = {
        "index.html": "workplace hub page",
        "employer-access-request.html": "employer access page",
        "redirect.html": "redirect page",
    }
    for filename, content in pages.items():
        (tmp_path / filename).write_text(content, encoding="utf-8")

    monkeypatch.setattr(main, "DIST_DIR", tmp_path)
    client = TestClient(main.app)

    routes = {
        "/": "workplace hub page",
        "/employer-access-request": "employer access page",
        "/workplace-hub.html": "workplace hub page",
        "/employer-access-request.html": "employer access page",
        "/employer-access.html": "employer access page",
        "/redirect.html": "redirect page",
    }

    for route, expected_content in routes.items():
        response = client.get(route)
        assert response.status_code == 200, route
        assert expected_content in response.text, route
