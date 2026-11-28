"""fetch-page: no answer, a name that does not resolve, a timeout (PLAN.md, "fetch-page")."""

import json
import ssl
from typing import ClassVar

import pytest

from tests.site import closed_address, raw_server, silent_address
from webtools import fetch_page


def result_of(fetch, *argv):
    code, out, err = fetch(*argv, "--json")
    return code, json.loads(out), err


def test_a_refused_connection_is_unreachable(fetch):
    code, result, err = result_of(fetch, closed_address())
    assert (code, result["verdict"], result["status"]) == (5, "unreachable", None)
    assert "the connection to 127.0.0.1 was refused" in result["detail"]
    assert "Check the address and the connection" in err


def test_a_name_that_does_not_resolve_is_unreachable(fetch, network_guard):
    network_guard.expect("nowhere.example.invalid")
    code, result, _err = result_of(fetch, "https://nowhere.example.invalid/page")
    assert (code, result["verdict"]) == (5, "unreachable")
    assert "nowhere.example.invalid" in result["detail"] and "does not resolve" in result["detail"]


def test_a_site_that_never_answers_is_unreachable_after_the_timeout(fetch):
    sock, address = silent_address()
    try:
        code, result, _err = result_of(fetch, address, "--timeout", "0.2")
    finally:
        sock.close()
    assert (code, result["verdict"]) == (5, "unreachable")
    assert "no answer within 0.2 seconds" in result["detail"]


def test_a_site_that_closes_without_answering_is_unreachable(fetch):
    stop, address = raw_server(b"")
    try:
        code, result, _ = result_of(fetch, address)
    finally:
        stop()
    assert (code, result["verdict"]) == (5, "unreachable")
    assert "closed the connection" in result["detail"]


def test_an_answer_that_is_not_http_is_could_not_tell(fetch):
    stop, address = raw_server(b"this is not http\r\n\r\n")
    try:
        code, result, err = result_of(fetch, address)
    finally:
        stop()
    assert (code, result["verdict"]) == (6, "could not tell")
    assert "not readable HTTP" in result["detail"]
    assert "Traceback" not in err


class FakeHTTPS:
    made: ClassVar[list] = []

    def __init__(self, host, port, timeout, context):
        FakeHTTPS.made.append({"host": host, "port": port, "timeout": timeout, "context": context})

    def request(self, *args, **kwargs):
        raise ssl.SSLCertVerificationError("certificate verify failed: unable to get local issuer")

    def close(self):
        pass


def test_https_checks_the_certificate_and_a_failure_is_could_not_tell(fetch, monkeypatch):
    FakeHTTPS.made = []
    monkeypatch.setattr(fetch_page.http.client, "HTTPSConnection", FakeHTTPS)
    code, result, _err = result_of(fetch, "https://secure.example.test/p", "--timeout", "7")
    made = FakeHTTPS.made[0]
    assert (made["host"], made["port"], made["timeout"]) == ("secure.example.test", None, 7.0)
    assert made["context"].verify_mode == ssl.CERT_REQUIRED and made["context"].check_hostname
    assert (code, result["verdict"]) == (6, "could not tell")
    assert "the secure connection failed" in result["detail"]
    assert "certificate verify failed" in result["detail"]


@pytest.mark.parametrize(
    "problem, words",
    [
        (ConnectionResetError(54, "Connection reset by peer"), "Connection reset by peer"),
        (OSError(51, "Network is unreachable"), "Network is unreachable"),
    ],
)
def test_other_connection_failures_are_unreachable_in_plain_words(
    fetch, monkeypatch, problem, words
):
    class Failing(FakeHTTPS):
        def request(self, *args, **kwargs):
            raise problem

    monkeypatch.setattr(fetch_page.http.client, "HTTPSConnection", Failing)
    code, result, err = result_of(fetch, "https://secure.example.test/p")
    assert (code, result["verdict"]) == (5, "unreachable")
    assert words in result["detail"]
    assert "Traceback" not in err
