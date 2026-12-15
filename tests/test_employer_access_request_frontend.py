from pathlib import Path


def test_employer_access_form_uses_public_submission_endpoint():
    source = (
        Path(__file__).resolve().parents[1]
        / "frontend/src/pages/EmployerAccessRequest.jsx"
    ).read_text()

    assert "fetch('/api/public/employer-access-requests'" in source
    assert "fetch('/api/employer-access-requests'" not in source


def test_employer_access_form_displays_backend_request_id():
    source = (
        Path(__file__).resolve().parents[1]
        / "frontend/src/pages/EmployerAccessRequest.jsx"
    ).read_text()

    assert "{result.request?.id || result.request_id || 'Pending'}" in source
