"""fetch-page: the verdict for one answer (PLAN.md, "fetch-page")."""

import pytest

from webtools.fetch_page import classify

PLAIN = "https://news.example.test/story"


def verdict(status, headers=None, final_url=PLAIN, kind="html", body=b"", title=""):
    return classify(status, headers or {}, final_url, kind, body, title)


@pytest.mark.parametrize(
    "status, expected",
    [
        (200, ("ok", None)),
        (404, ("broken", None)),
        (410, ("broken", None)),
        (401, ("refused", "status")),
        (403, ("refused", "status")),
        (429, ("later", None)),
        (503, ("later", None)),
        (500, ("could not tell", None)),
        (418, ("could not tell", None)),
        (304, ("could not tell", None)),
    ],
)
def test_the_status_alone_gives_the_verdict_for_a_plain_page(status, expected):
    assert verdict(status) == expected


@pytest.mark.parametrize(
    "title",
    [
        "Just a moment...",
        "Just a moment…",
        "ACCESS DENIED",
        "Attention Required! | Example",
        "Are you a robot?",
        "Please verify you are human",
        "Security check",
    ],
)
def test_a_200_whose_title_shows_a_bot_check_is_refused(title):
    assert verdict(200, title=title) == ("refused", "title")


def test_an_ordinary_title_is_not_a_refusal():
    assert verdict(200, title="A moment in history: access to the archive") == ("ok", None)


@pytest.mark.parametrize(
    "final_url",
    [
        "https://site.example.test/login",
        "https://site.example.test/account/login?next=/story",
        "https://site.example.test/signin",
        "https://site.example.test/users/sign-in",
        "https://site.example.test/sign_in/",
        "https://accounts.example.test/start",
        "https://login.example.test/",
        "https://signin.example.test/",
        "https://auth.example.test/flow",
        "https://sso.example.test/",
    ],
)
def test_a_200_at_a_sign_in_address_is_refused(final_url):
    assert verdict(200, final_url=final_url) == ("refused", "sign-in address")


@pytest.mark.parametrize(
    "final_url",
    [
        "https://site.example.test/blog/loginless-design",
        "https://site.example.test/catalogue",
        "https://myaccounts.example.test/story",
    ],
)
def test_an_address_that_only_contains_sign_in_letters_is_not_a_refusal(final_url):
    assert verdict(200, final_url=final_url) == ("ok", None)


def test_a_cloudflare_challenge_header_is_refused_even_with_an_ordinary_page():
    assert verdict(200, headers={"cf-mitigated": "challenge"}) == ("refused", "challenge header")


@pytest.mark.parametrize(
    "marker", [b"challenge-platform", b"cf-chl-opt", b"g-recaptcha", b"h-captcha", b"cf-turnstile"]
)
def test_challenge_markup_in_a_small_html_page_is_refused(marker):
    body = b"<html><body><div class='" + marker + b"'></div></body></html>"
    assert verdict(200, body=body) == ("refused", "challenge markup")


def test_challenge_markup_in_a_large_page_is_not_a_refusal():
    body = (
        b"<html><body><p>"
        + b"words " * 10000
        + b"</p><div class='g-recaptcha'></div></body></html>"
    )
    assert verdict(200, body=body) == ("ok", None)


def test_challenge_markup_in_a_pdf_is_not_a_refusal():
    assert verdict(200, kind="pdf", body=b"%PDF-1.4 g-recaptcha") == ("ok", None)


def test_a_small_page_whose_only_form_asks_for_a_password_is_refused():
    body = b'<html><body><form><input type="password" name="pw"></form></body></html>'
    assert verdict(200, body=body) == ("refused", "password form")


def test_a_password_field_inside_an_article_page_is_not_a_refusal():
    body = (
        b"<html><body><article><p>How to choose one.</p></article>"
        b"<form><input type=password></form></body></html>"
    )
    assert verdict(200, body=body) == ("ok", None)


def test_a_bot_check_served_as_503_is_refused_not_later():
    assert verdict(503, title="Just a moment...") == ("refused", "title")


def test_a_bot_check_served_as_429_is_still_later():
    assert verdict(429, title="Just a moment...") == ("later", None)


def test_a_404_at_a_sign_in_address_is_broken():
    assert verdict(404, final_url="https://site.example.test/login") == ("broken", None)


# Settled 11 (beyond-ai's Request 14): a Friendly Captcha page passed as ok.

FRIENDLY = (
    b"<!DOCTYPE html><html><head><title>Example Press -- Verification required!</title>"
    b'<script type="module" src="https://cdn.example.test/@friendlycaptcha/sdk/site.min.js"></script>'
    b"</head><body><h1>Verification required!</h1><p>Please complete this challenge.</p>"
    b'<div class="frc-captcha" data-sitekey="x"></div></body></html>'
)


@pytest.mark.parametrize(
    "title",
    [
        "Example Press -- Verification required!",
        "Please complete this challenge",
        "Verify you are a human",
        "Checking your browser before accessing",
        "One more step",
    ],
)
def test_the_new_bot_check_titles_are_refused(title):
    assert verdict(200, title=title) == ("refused", "title")


def test_the_friendly_captcha_page_as_beyond_ai_met_it_is_refused_by_its_title():
    assert verdict(200, body=FRIENDLY, title="Example Press -- Verification required!") == (
        "refused",
        "title",
    )


@pytest.mark.parametrize("marker", [b"friendlycaptcha", b"frc-captcha"])
def test_friendly_captchas_markup_is_refused_with_a_neutral_title(marker):
    body = b"<html><body><div class='" + marker + b"'></div><p>Hello.</p></body></html>"
    assert verdict(200, body=body, title="Example Press") == ("refused", "challenge markup")


def test_a_small_page_mentioning_captcha_anywhere_is_refused_by_the_general_test():
    body = b"<html><body><div id='newcaptcha-widget'></div><p>Wait.</p></body></html>"
    assert verdict(200, body=body, title="Example Press") == ("refused", "captcha")


def test_a_captcha_on_an_article_page_is_not_a_refusal():
    body = (
        b"<html><body><article><p>The story.</p></article><div class='captcha'></div></body></html>"
    )
    assert verdict(200, body=body, title="A story") == ("ok", None)


def test_a_long_page_that_mentions_verification_required_in_its_text_is_ok():
    body = (
        b"<html><body><article><h1>How banks check</h1><p>"
        + b"Verification required is a phrase banks use. " * 2000
        + b"</p></article></body></html>"
    )
    assert verdict(200, body=body, title="How banks check") == ("ok", None)


# Settled 13: Cloudflare adds its passive script to ordinary pages it lets through.

PASSIVE = b"/cdn-cgi/challenge-platform/scripts/jsd/main.js?ray=x"


def page_with(script, rest=b""):
    return (
        b"<html><body><h1>Old error codes</h1><p>What each number means.</p><script>var u='"
        + script
        + b"';</script>"
        + rest
        + b"</body></html>"
    )


@pytest.mark.parametrize(
    "script",
    [
        PASSIVE,
        b"/cdn-cgi/challenge-platform/h/b/scripts/jsd/main.js",
        rb"\/cdn-cgi\/challenge-platform\/scripts\/jsd\/main.js",
        rb"\/cdn-cgi\/challenge-platform\/h\/g\/scripts\/jsd\/main.js",
        PASSIVE.upper(),
    ],
)
def test_cloudflares_passive_script_alone_is_not_a_refusal(script):
    assert verdict(200, body=page_with(script), title="Old error codes") == ("ok", None)


@pytest.mark.parametrize(
    "script",
    [
        b"/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1?ray=x",
        b"/cdn-cgi/challenge-platform/orchestrate/jsch/v1",
        b"/cdn-cgi/challenge-platform/scripts/other/main.js",
        b"/cdn-cgi/challenge-platform/scripts/jsdx/main.js",
        b"/cdn-cgi/challenge-platform/h/b/c/scripts/jsd/main.js",
        b"/cdn-cgi/challenge-platform",
    ],
)
def test_any_other_challenge_platform_path_is_still_refused(script):
    assert verdict(200, body=page_with(script)) == ("refused", "challenge markup")


@pytest.mark.parametrize(
    "rest",
    [
        b"<script src='/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1'></script>",
        b"<div class='cf-turnstile'></div>",
        b"<form id='cf-chl-form'></form>",
        b"<div class='g-recaptcha'></div>",
    ],
)
def test_a_real_challenge_sign_beside_the_passive_script_is_still_refused(rest):
    assert verdict(200, body=page_with(PASSIVE, rest)) == ("refused", "challenge markup")


def test_a_challenge_page_with_the_passive_script_is_still_refused_by_header_or_title():
    body = page_with(PASSIVE)
    by_header = verdict(200, headers={"cf-mitigated": "challenge"}, body=body)
    assert by_header == ("refused", "challenge header")
    assert verdict(200, body=body, title="Just a moment...") == ("refused", "title")


def test_a_password_form_beside_the_passive_script_is_still_refused():
    body = page_with(PASSIVE, b"<form><input type='password'></form>")
    assert verdict(200, body=body) == ("refused", "password form")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("status", [201, 202, 204, 205, 206])
def test_a_success_other_than_200_and_203_is_not_known_to_be_the_page(status):
    assert verdict(status) == ("could not tell", None)


def test_a_203_is_the_page_passed_on_by_a_go_between():
    assert verdict(203) == ("ok", None)
