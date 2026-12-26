"""Shared fixtures.

The network guard enforces L1 for the whole suite: every test runs with name lookups and
connections limited to 127.0.0.1 (and the name "localhost"). Anything else is refused, recorded,
and fails the test at teardown unless the test said it expected it (network_guard.expect).
"""

import socket
from pathlib import Path

import pytest


def pytest_collection_modifyitems(items):
    """Mark the tests named in waiting.txt as failing until their code is here."""
    waiting = set(Path(__file__).with_name("waiting.txt").read_text().splitlines())
    for item in items:
        if item.nodeid in waiting:
            item.add_marker(pytest.mark.xfail(strict=True, reason="waiting for the code"))

LOCAL = {"127.0.0.1", "localhost"}


class NetworkGuard:
    def __init__(self):
        self.expected = set()
        self.blocked = []

    def expect(self, host):
        self.expected.add(host)

    def block(self, host):
        self.blocked.append(host)

    def unexpected(self):
        return [h for h in self.blocked if h not in self.expected]


@pytest.fixture(autouse=True)
def network_guard(monkeypatch):
    guard = NetworkGuard()
    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect

    def getaddrinfo(host, *args, **kwargs):
        if host not in LOCAL:
            guard.block(host)
            raise socket.gaierror(
                socket.EAI_NONAME, f"lookup of {host!r} blocked by the test guard"
            )
        return real_getaddrinfo(host, *args, **kwargs)

    def connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in LOCAL:
            guard.block(address[0])
            raise ConnectionRefusedError(f"connection to {address[0]!r} blocked by the test guard")
        return real_connect(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    yield guard
    assert not guard.unexpected(), f"the test reached beyond 127.0.0.1: {guard.unexpected()}"


@pytest.fixture
def site():
    from tests.site import Site

    running = Site()
    yield running
    running.close()


FIXED_NOW = "2026-01-02T03:04:05Z"


@pytest.fixture
def fetch(capsys):
    """Run fetch-page's main in this process: returns (exit code, stdout, stderr)."""
    import datetime

    from webtools import fetch_page

    def clock():
        return datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)

    def run(*argv):
        code = fetch_page.main(list(argv), clock=clock)
        out, err = capsys.readouterr()
        return code, out, err

    return run


@pytest.fixture
def save(capsys):
    """Run save-page's main in this process: returns (exit code, stdout, stderr)."""
    import datetime

    from webtools import save_page

    def clock():
        return datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)

    def run(*argv):
        code = save_page.main([str(a) for a in argv], clock=clock, sleep=run.naps.append)
        out, err = capsys.readouterr()
        return code, out, err

    run.naps = []  # each pause save-page asked for, in seconds; never slept
    return run


@pytest.fixture
def folders(tmp_path):
    """The two folders save-page writes into: (sources, sources/text)."""
    sources = tmp_path / "sources"
    text = sources / "text"
    text.mkdir(parents=True)
    return sources, text
