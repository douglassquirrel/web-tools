"""fetch-page: redirects are followed by the command, at most 5 (PLAN.md, "fetch-page")."""

import json

import pytest

from tests.site import Answer, page, redirect


def facts(fetch, url):
    code, out, err = fetch(url, "--json")
    return code, json.loads(out), err


def test_two_redirects_are_followed_and_the_final_address_reported(fetch, site):
    site.routes["/a"] = redirect(site.url("/b"), 301)
    site.routes["/b"] = redirect("/c", 302)
    site.routes["/c"] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert code == 0
    assert (result["url"], result["final_url"]) == (site.url("/a"), site.url("/c"))
    assert (result["verdict"], result["status"], result["title"]) == ("ok", 200, "Arrived")
    assert [r["path"] for r in site.requests] == ["/a", "/b", "/c"]


@pytest.mark.parametrize("status", [303, 307, 308])
def test_every_kind_of_redirect_is_followed(fetch, site, status):
    site.routes["/a"] = redirect("/b", status)
    site.routes["/b"] = page()
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["final_url"]) == (0, site.url("/b"))


def test_five_redirects_are_followed(fetch, site):
    for n in range(5):
        site.routes[f"/{n}"] = redirect(f"/{n + 1}")
    site.routes["/5"] = page()
    code, result, _ = facts(fetch, site.url("/0"))
    assert (code, result["verdict"], result["final_url"]) == (0, "ok", site.url("/5"))


def test_six_redirects_are_could_not_tell_and_the_sixth_is_not_followed(fetch, site):
    for n in range(6):
        site.routes[f"/{n}"] = redirect(f"/{n + 1}")
    site.routes["/6"] = page()
    code, result, err = facts(fetch, site.url("/0"))
    assert code == 6
    assert result["verdict"] == "could not tell"
    assert result["status"] == 302
    assert result["final_url"] == site.url("/5")
    assert "more than 5 redirects" in result["detail"]
    assert "/6" not in [r["path"] for r in site.requests]
    assert err.startswith("fetch-page: ")


def test_a_redirect_to_a_sign_in_page_is_refused(fetch, site):
    site.routes["/story"] = redirect("/account/login?next=/story")
    site.routes["/account/login?next=/story"] = page(title="Welcome back")
    code, result, err = facts(fetch, site.url("/story"))
    assert code == 3
    assert (result["verdict"], result["refused_by"]) == ("refused", "sign-in address")
    assert "refused" in err


def test_a_redirect_to_an_ftp_address_is_not_followed(fetch, site):
    site.routes["/a"] = redirect("ftp://files.example.test/a.txt")
    code, result, _ = facts(fetch, site.url("/a"))
    assert code == 6
    assert "ftp://files.example.test/a.txt" in result["detail"]
    assert len(site.requests) == 1


def test_a_redirect_with_no_location_is_could_not_tell(fetch, site):
    site.routes["/a"] = Answer(302, b"", {"Content-Type": "text/plain"})
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["verdict"], result["status"]) == (6, "could not tell", 302)


def test_an_address_with_non_ascii_and_spaces_in_its_path_is_sent_encoded(fetch, site):
    site.routes["/caf%C3%A9/a%20b?q=%C3%A9"] = page(title="Encoded")
    code, result, _ = facts(fetch, site.url("/café/a%20b?q=é"))
    assert (code, result["title"]) == (0, "Encoded")


@pytest.mark.parametrize(
    "to",
    ["http://[::1/", "http://127.0.0.1:abc/", "http://127.0.0.1:99999/", "http://a..b/"],
)
def test_a_redirect_to_a_malformed_address_is_could_not_tell(fetch, site, to):
    site.routes["/a"] = redirect(to)
    code, result, err = facts(fetch, site.url("/a"))
    assert (code, result["verdict"], result["status"]) == (6, "could not tell", 302)
    assert f"a redirect to {to}, which " in result["detail"]
    assert err.startswith("fetch-page: could not tell what came back: ")
    assert len(site.requests) == 1


def test_a_redirect_with_a_space_in_its_path_is_still_followed(fetch, site):
    site.routes["/a"] = redirect("/b c")
    site.routes["/b%20c"] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["title"]) == (0, "Arrived")


def as_sent(address):
    """An address as a header carries it when a site writes it in raw UTF-8."""
    return address.encode("utf-8").decode("latin-1")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "to, asked",
    [
        ("/café", "/caf%C3%A9"),
        ("/voilà", "/voil%C3%A0"),
        ("/Å/…", "/%C3%85/%E2%80%A6"),
        ("/a?q=é", "/a?q=%C3%A9"),
    ],
)
def test_a_redirect_written_in_raw_utf_8_goes_where_it_says(fetch, site, to, asked):
    site.routes["/a"] = redirect(as_sent(to))
    site.routes[asked] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["title"], result["final_url"]) == (0, "Arrived", site.url(to))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_redirect_in_another_character_set_is_asked_for_byte_by_byte(fetch, site):
    site.routes["/a"] = redirect("/caf\xe9")
    site.routes["/caf%E9"] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["title"]) == (0, "Arrived")
