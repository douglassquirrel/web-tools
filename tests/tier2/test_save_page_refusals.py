"""save-page: what it refuses before any request (PLAN.md, "save-page")."""

import pytest

from tests.site import page


def test_a_second_run_with_the_same_name_is_refused_and_changes_nothing(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(text="words " * 150)
    assert save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)[0] == 0
    before = {p: p.read_bytes() for p in sources.rglob("*") if p.is_file()}
    site.requests.clear()
    code, out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, out) == (2, "")
    assert f"{sources / 'p.html'} already exists" in err
    assert {p: p.read_bytes() for p in sources.rglob("*") if p.is_file()} == before
    assert site.requests == []


@pytest.mark.parametrize(
    "where, existing",
    [("sources", "p.pdf"), ("sources", "p.html"), ("text", "p.html.txt"), ("text", "p.notes")],
)
def test_any_existing_name_dot_something_in_either_folder_blocks_it(
    save, site, folders, where, existing
):
    sources, text = folders
    blocker = (sources if where == "sources" else text) / existing
    blocker.write_bytes(b"there first")
    code, _out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert code == 2
    assert f"{blocker} already exists" in err and "choose another name" in err
    assert blocker.read_bytes() == b"there first"
    assert site.requests == []


def test_a_name_that_only_starts_the_same_does_not_block(save, site, folders):
    sources, text = folders
    (sources / "pages.html").write_bytes(b"another")
    site.routes["/p"] = page(text="words " * 150)
    assert save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)[0] == 0


@pytest.mark.parametrize("name", ["a/b", "../up", ".hidden", "", "  "])
def test_a_name_that_is_not_a_plain_file_name_is_refused(save, site, folders, name):
    sources, text = folders
    code, _out, err = save(site.url("/p"), "--name", name, "--into", sources, "--text-into", text)
    assert code == 2
    assert "plain file name" in err
    assert site.requests == []


def test_a_name_with_spaces_quotes_and_accents_is_used_as_given(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(text="words " * 150)
    name = 'Café "it\'s" $HOME'
    code, _out, _err = save(site.url("/p"), "--name", name, "--into", sources, "--text-into", text)
    assert code == 0
    assert (sources / f"{name}.html").exists() and (text / f"{name}.html.txt").exists()


@pytest.mark.parametrize("missing", ["--into", "--text-into"])
def test_a_folder_that_does_not_exist_is_refused(save, site, folders, missing):
    sources, text = folders
    args = {"--into": sources, "--text-into": text}
    args[missing] = sources / "nowhere"
    code, _out, err = save(site.url("/p"), "--name", "p", *[x for kv in args.items() for x in kv])
    assert code == 2
    assert f"{sources / 'nowhere'} is not a folder" in err
    assert site.requests == []


def test_an_address_that_is_not_http_is_refused(save, folders):
    sources, text = folders
    code, _out, err = save(
        "ftp://f.example.test/a", "--name", "p", "--into", sources, "--text-into", text
    )
    assert code == 2 and "only http and https" in err


def test_a_bad_timeout_is_refused(save, site, folders):
    sources, text = folders
    code, _out, err = save(
        site.url("/p"), "--name", "p", "--into", sources, "--text-into", text, "--timeout", "0"
    )
    assert code == 2 and "timeout" in err
    assert site.requests == []


def test_an_address_without_a_name_is_a_usage_error(save, site, folders):
    sources, text = folders
    code, _out, err = save(site.url("/p"), "--into", sources, "--text-into", text)
    assert code == 2 and "--name" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "arguments",
    [["--nam", "story"], ["--name", "story", "--time", "5"], ["--name", "story", "--dry"]],
)
def test_a_shortened_flag_is_refused_before_any_request(save, site, folders, arguments):
    sources, text = folders
    code, out, err = save(site.url("/"), *arguments, "--into", sources, "--text-into", text)
    assert (code, out) == (2, "")
    assert "unrecognized arguments: --" in err
    assert site.requests == []
