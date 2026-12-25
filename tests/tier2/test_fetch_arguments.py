"""fetch-page: the arguments are checked before any request (PLAN.md, "fetch-page")."""

import pytest

from tests.site import page


def test_an_ftp_address_is_refused_before_any_request(fetch):
    code, out, err = fetch("ftp://files.example.test/a.txt")
    assert (code, out) == (2, "")
    assert "only http and https" in err
    assert err.startswith("fetch-page: ")


def test_a_file_address_is_refused_before_any_request(fetch):
    code, out, err = fetch("file:///etc/hosts")
    assert (code, out) == (2, "")
    assert "only http and https" in err


def test_a_save_path_that_exists_is_refused_and_left_unchanged(fetch, site, tmp_path):
    target = tmp_path / "kept.html"
    target.write_bytes(b"what was there")
    code, _out, err = fetch(site.url("/"), "--save", str(target))
    assert code == 2
    assert "already exists" in err and "kept.html" in err
    assert target.read_bytes() == b"what was there"
    assert site.requests == []


def test_a_save_path_whose_folder_is_missing_is_refused(fetch, site, tmp_path):
    code, _out, err = fetch(site.url("/"), "--save", str(tmp_path / "nowhere" / "page.html"))
    assert code == 2
    assert "folder" in err and "does not exist" in err
    assert site.requests == []


@pytest.mark.parametrize("value", ["0", "-3", "soon", "nan", "inf"])
def test_a_timeout_that_is_not_a_positive_number_is_refused(fetch, site, value):
    code, _out, err = fetch(site.url("/"), "--timeout", value)
    assert code == 2
    assert "timeout" in err
    assert site.requests == []


def test_no_address_is_a_usage_error(fetch):
    code, _out, err = fetch()
    assert code == 2
    assert "usage: fetch-page" in err


def test_help_names_every_verdict_and_exit_code(fetch):
    code, out, _err = fetch("--help")
    assert code == 0
    for words in ["ok", "broken", "refused", "later", "unreachable", "could not tell"]:
        assert words in out
    for exit_code in range(10):
        if exit_code != 1:
            assert f"  {exit_code} " in out


@pytest.mark.parametrize(
    "shortened",
    [
        ["--sav", "page.html"],
        ["--jso"],
        ["--time", "5"],
        ["--dry"],
        ["--name"],
    ],
)
def test_a_shortened_flag_is_refused_before_any_request(fetch, site, shortened):
    code, out, err = fetch(site.url("/"), *shortened)
    assert (code, out) == (2, "")
    assert f"unrecognized arguments: {shortened[0]}" in err
    assert site.requests == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("value", ["1e10", "86401"])
def test_a_timeout_of_more_than_a_day_is_refused(fetch, site, value):
    code, out, err = fetch(site.url("/"), "--timeout", value)
    assert (code, out) == (2, "")
    assert "at most 86400" in err and repr(value) in err
    assert site.requests == []


def test_a_timeout_of_a_day_is_accepted(fetch, site):
    site.routes["/"] = page()
    assert fetch(site.url("/"), "--timeout", "86400")[0] == 0
