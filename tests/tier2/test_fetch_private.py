"""fetch-page: a page out on the web cannot send the fetch to this machine or a private network.

Every server here is on 127.0.0.1, so a stand-in says at which address a port is reached.
"""

import json
import socket

import pytest

from tests.site import Site, page, redirect, silent_address
from webtools import fetch_page

OUT_ON_THE_WEB = "93.184.215.14"


@pytest.fixture
def web(monkeypatch):
    """A second site, which fetch-page takes to be out on the web."""
    running = Site()
    real = getattr(fetch_page, "_peer_address", None)
    port = running.server.server_address[1]

    def peer_address(sock):
        return OUT_ON_THE_WEB if sock.getpeername()[1] == port else real(sock)

    monkeypatch.setattr(fetch_page, "_peer_address", peer_address, raising=False)
    yield running
    running.close()


def facts(fetch, url, *flags):
    code, out, err = fetch(url, "--json", *flags)
    return code, json.loads(out), err


def test_a_redirect_from_the_web_to_this_machine_is_sent_nothing(fetch, web, site, tmp_path):
    site.routes["/secret"] = page(title="A local service")
    web.routes["/a"] = redirect(site.url("/secret"))
    target = tmp_path / "p.html"
    code, result, err = facts(fetch, web.url("/a"), "--save", str(target))
    said = (
        f"a redirect to {site.url('/secret')}, which is on this machine or a private network "
        "(127.0.0.1): nothing was sent there"
    )
    assert (code, result["verdict"], result["detail"]) == (6, "could not tell", said)
    assert (result["status"], result["final_url"]) == (302, web.url("/a"))
    assert site.requests == []
    assert err == f"fetch-page: could not tell what came back: {said}. Nothing was saved.\n"
    assert not target.exists()


def test_a_name_that_points_to_this_machine_is_found_out(fetch, web, site, network_guard):
    network_guard.expect("::1")  # tried first for localhost, and refused by the guard
    port = site.server.server_address[1]
    web.routes["/a"] = redirect(f"http://localhost:{port}/secret")
    code, result, _ = facts(fetch, web.url("/a"))
    assert (code, result["verdict"]) == (6, "could not tell")
    assert site.requests == []


def test_not_even_a_secure_connection_is_begun_with_this_machine(fetch, web):
    listening, address = silent_address()
    with listening:
        web.routes["/a"] = redirect(address.replace("http:", "https:"))
        code, result, _ = facts(fetch, web.url("/a"), "--timeout", "2")
        connection, _ = listening.accept()
        with connection:
            connection.settimeout(2)
            assert connection.recv(100) == b""
    assert (code, "nothing was sent there" in result["detail"]) == (6, True)


def test_this_machine_is_not_reached_by_way_of_the_web(fetch, web, site):
    site.routes["/a"] = redirect(web.url("/b"))
    web.routes["/b"] = redirect(site.url("/secret"))
    code, _, _ = facts(fetch, site.url("/a"))
    assert code == 6
    assert [r["path"] for r in site.requests] == ["/a"]


def test_an_address_of_this_machine_given_by_the_caller_may_redirect_within_it(fetch, web, site):
    site.routes["/a"] = redirect("/b")
    site.routes["/b"] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["title"], result["detail"]) == (0, "Arrived", None)


def test_a_redirect_within_the_web_is_followed(fetch, web):
    web.routes["/a"] = redirect("/b")
    web.routes["/b"] = page(title="Arrived")
    code, result, _ = facts(fetch, web.url("/a"))
    assert (code, result["title"], result["detail"]) == (0, "Arrived", None)


def test_save_page_keeps_nothing_from_this_machine(save, web, site, folders):
    sources, text = folders
    site.routes["/secret"] = page(text="words " * 150)
    web.routes["/a"] = redirect(site.url("/secret"))
    code, out, err = save(web.url("/a"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, out) == (6, "")
    assert "on this machine or a private network" in err
    assert site.requests == []
    assert [p.name for p in sources.rglob("*")] == ["text"]


@pytest.mark.parametrize(
    "reached",
    ["2600:1f18:22:33:aaaa:bbbb:cccc:1", "2600:1f18:22:33::7"],
    ids=["this machine", "its neighbour"],
)
def test_the_public_address_of_this_machine_or_a_neighbour_is_sent_nothing(
    fetch, web, site, monkeypatch, reached
):
    real = fetch_page._peer_address
    port = site.server.server_address[1]
    monkeypatch.setattr(
        fetch_page,
        "_peer_address",
        lambda sock: reached if sock.getpeername()[1] == port else real(sock),
    )
    monkeypatch.setattr(
        fetch_page, "_own_address", lambda sock: "2600:1f18:22:33:aaaa:bbbb:cccc:1", raising=False
    )
    web.routes["/a"] = redirect(site.url("/secret"))
    code, result, _ = facts(fetch, web.url("/a"))
    assert (code, "nothing was sent there" in str(result["detail"])) == (6, True)
    assert site.requests == []


# The first address: only one that is plainly local as written may lead here.


@pytest.fixture
def names_here(monkeypatch):
    """Every name leads to 127.0.0.1, as a name on the web can be made to."""
    real = socket.getaddrinfo
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda _host, *args, **kwargs: real("127.0.0.1", *args, **kwargs)
    )


def named(site, host, path):
    return f"http://{host}:{site.server.server_address[1]}{path}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_on_the_web_that_leads_to_this_machine_is_sent_nothing(
    fetch, site, names_here, tmp_path
):
    site.routes["/x"] = page(title="A local service")
    address, target = named(site, "news.example.org", "/x"), tmp_path / "p.html"
    code, result, err = facts(fetch, address, "--save", str(target))
    said = (
        f"{address}, which is on this machine or a private network (127.0.0.1): "
        "nothing was sent there; if it is meant, give the number in place of the name"
    )
    assert (code, result["verdict"], result["detail"]) == (6, "could not tell", said)
    assert (result["status"], result["final_url"]) == (None, address)
    assert site.requests == []
    assert err == f"fetch-page: could not tell what came back: {said}. Nothing was saved.\n"
    assert not target.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_save_page_keeps_nothing_by_a_name_that_leads_to_this_machine(
    save, site, folders, names_here
):
    sources, text = folders
    site.routes["/x"] = page(text="words " * 150)
    address = named(site, "news.example.org", "/x")
    code, out, err = save(address, "--name", "p", "--into", sources, "--text-into", text)
    assert (code, out, "give the number" in err) == (6, "", True)
    assert site.requests == []


def test_a_name_that_is_plainly_local_is_fetched_and_may_redirect_within(fetch, site, names_here):
    site.routes["/a"] = redirect(named(site, "wiki.internal", "/b"))
    site.routes["/b"] = page(title="Arrived")
    code, result, _ = facts(fetch, named(site, "shop.test", "/a"))
    assert (code, result["title"]) == (0, "Arrived")
