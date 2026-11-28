"""fetch-page: what counts as one fetchable address (PLAN.md, "fetch-page")."""

import pytest

from webtools.fetch_page import UsageError, check_address


@pytest.mark.parametrize(
    "address",
    [
        "https://news.example.test/story",
        "http://news.example.test:8080/a/b?q=1#part",
        "HTTPS://News.Example.Test/",
        "https://news.example.test/caf%C3%A9",
        "https://news.example.test/café",
    ],
)
def test_an_http_or_https_address_is_accepted_as_given(address):
    assert check_address(address) == address


@pytest.mark.parametrize(
    "address, words",
    [
        ("file:///etc/hosts", "only http and https"),
        ("ftp://files.example.test/a.txt", "only http and https"),
        ("javascript:alert(1)", "only http and https"),
        ("news.example.test/story", "only http and https"),
        ("", "no address"),
        ("https:///story", "no host"),
        ("https://news.example.test/a https://news.example.test/b", "one address"),
        ("https://news.example.test/a\nhttps://news.example.test/b", "one address"),
        ("https://news.example.test:notaport/", "port"),
    ],
)
def test_anything_else_is_refused_with_a_plain_reason(address, words):
    with pytest.raises(UsageError) as caught:
        check_address(address)
    assert words in str(caught.value)
