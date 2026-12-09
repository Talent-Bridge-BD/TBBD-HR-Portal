import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

APP = ROOT / "frontend/src/App.jsx"
MAIN = ROOT / "frontend/src/main.jsx"
LANDING_PAGE = ROOT / "applications/signin-landing-page"
COMPONENT = LANDING_PAGE / "SignInLandingPage-v1-approved.jsx"
CSS = LANDING_PAGE / "SignInLandingPage-v1-approved.css"
BANNER = LANDING_PAGE / "signin-landing-banner.jpeg"
LOGO = LANDING_PAGE / "signin-landing-logo.png"
SCREENSHOT = LANDING_PAGE / "approved-signin-page-v1.png"

APP_SOURCE = APP.read_text(encoding="utf-8")
MAIN_SOURCE = MAIN.read_text(encoding="utf-8")
SOURCE = COMPONENT.read_text(encoding="utf-8")
STYLES = CSS.read_text(encoding="utf-8")


def test_all_existing_authentication_urls_are_preserved():
    expected_urls = {
        "STAFF_LOGIN_URL": (
            "/.auth/login/aad?post_login_redirect_uri=%2F%3Fportal%3D1"
        ),
        "EMPLOYER_LOGIN_URL": (
            "https://employer.talentbridgebd.com/"
            ".auth/login/TBBDEmployerExternalID"
        ),
        "CANDIDATE_LOGIN_URL": (
            "/.auth/login/TBBDCandidateExternalID?"
            "post_login_redirect_uri=%2F%3FauthMode%3Dcandidate"
        ),
        "CANDIDATE_REGISTRATION_URL": (
            "/.auth/login/TBBDCandidateExternalID?"
            "prompt=create&post_login_redirect_uri="
            "%2F%3FauthMode%3Dcandidate%26registration%3D1"
        ),
    }

    for name, expected in expected_urls.items():
        match = re.search(
            rf"""const\s+{name}\s*=\s*(['"])(.*?)\1""",
            APP_SOURCE,
            re.DOTALL,
        )
        assert match, f"{name} is missing from App.jsx"
        assert match.group(2) == expected, f"{name} has changed"


def test_approved_landing_page_contains_all_four_access_cards():
    expected_cards = {
        "candidate-access": (
            "Candidate Sign In",
            "For Job Seekers",
            "candidateLoginUrl",
        ),
        "registration-access": (
    "New Candidate Registration",
    "New Candidates",
    "candidateRegistrationUrl",
),
"employer-access": (
    "Employer Access Request & Sign In",
    "For Employers",
    "'/employer-access-request'",
),
"staff-access": (
    "Staff & Administrator Sign In",
    "Authorized Personnel",
    "staffLoginUrl",
),
    }

    for card_id, (title, label, destination) in expected_cards.items():
        match = re.search(
            rf"\{{\s*id:\s*'{re.escape(card_id)}',(.*?)\n\s*\}},",
            SOURCE,
            re.DOTALL,
        )
        assert match, f"Access card {card_id} is missing"

        card = match.group(1)
        assert f"title: '{title}'" in card
        assert f"label: '{label}'" in card
        assert f"href: {destination}" in card


def test_approved_landing_page_uses_configured_card_destinations():
    assert "hubCards.map((card) =>" in SOURCE
    assert "href={card.href}" in SOURCE
    assert "workplace-hub-card" in SOURCE


def test_main_portal_uses_approved_landing_page():
    assert (
        "import WorkplaceHub from "
        "'../../applications/signin-landing-page/"
        "SignInLandingPage-v1-approved'"
    ) in APP_SOURCE

    assert "if (!auth?.authenticated && !isCandidateMode)" in APP_SOURCE
    assert "<WorkplaceHub" in APP_SOURCE
    assert "staffLoginUrl={STAFF_LOGIN_URL}" in APP_SOURCE
    assert "employerLoginUrl={EMPLOYER_LOGIN_URL}" in APP_SOURCE
    assert "candidateLoginUrl={CANDIDATE_LOGIN_URL}" in APP_SOURCE
    assert "candidateRegistrationUrl={CANDIDATE_REGISTRATION_URL}" in APP_SOURCE


def test_approved_design_assets_and_styles_are_integrated():
    assert BANNER.is_file(), "Approved landing-page banner is missing"
    assert LOGO.is_file(), "Approved landing-page logo is missing"
    assert SCREENSHOT.is_file(), "Approved v1 reference screenshot is missing"

    assert "workplaceHubBanner" in SOURCE
    assert "workplaceHubLogo" in SOURCE

    css_import = (
        "import '../../applications/signin-landing-page/"
        "SignInLandingPage-v1-approved.css'"
    )
    assert css_import in MAIN_SOURCE

    assert MAIN_SOURCE.index("import './styles.css'") < MAIN_SOURCE.index(
        css_import
    ) < MAIN_SOURCE.index("import './index.css'")

    assert ".workplace-hub-shell" in STYLES
    assert ".workplace-hub-card" in STYLES
    assert ".workplace-hub-hero" in STYLES


def test_old_workplace_hub_implementation_is_not_imported():
    assert "from './components/WorkplaceHub'" not in APP_SOURCE
    assert "import './styles/WorkplaceHub.css'" not in MAIN_SOURCE
