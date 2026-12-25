"""fetch-page: which addresses are out on the web."""

import pytest

from webtools import fetch_page


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "address", ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c", "::ffff:93.184.215.14"]
)
def test_an_address_out_on_the_web_is_public(address):
    assert fetch_page.is_public(address) is True


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "127.8.9.10",
        "10.0.0.7",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",
        "100.100.100.100",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fe80::1%en0",
        "fd12:3456::1",
        "fec0::1",
        "::ffff:127.0.0.1",
        "::ffff:192.168.1.1",
    ],
)
def test_this_machine_and_private_networks_are_not_public(address):
    assert fetch_page.is_public(address) is False
