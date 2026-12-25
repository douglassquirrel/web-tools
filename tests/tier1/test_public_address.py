"""fetch-page: which addresses are out on the web."""

import pytest

from webtools import fetch_page


@pytest.mark.parametrize(
    "address", ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c", "::ffff:93.184.215.14"]
)
def test_an_address_out_on_the_web_is_public(address):
    assert fetch_page.is_public(address) is True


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


@pytest.mark.parametrize("address", ["64:ff9b::93.184.215.14", "2002:5db8:d70e::1"])
def test_a_public_address_carried_in_a_newer_one_is_public(address):
    assert fetch_page.is_public(address) is True


@pytest.mark.parametrize(
    "address", ["64:ff9b::192.168.1.1", "2002:c0a8:101::1", "::127.0.0.1", "64:ff9b:1::1"]
)
def test_a_private_address_carried_in_a_newer_one_is_not_public(address):
    assert fetch_page.is_public(address) is False


@pytest.mark.parametrize(
    ("address", "own", "near"),
    [
        ("2600:1f18:22:33::7", "2600:1f18:22:33:aaaa::1", True),
        ("2600:1f18:22:34::7", "2600:1f18:22:33:aaaa::1", False),
        ("93.184.215.14", "93.184.215.14", True),
        ("93.184.215.15", "93.184.215.14", False),
        ("93.184.215.14", "2600:1f18:22:33::7", False),
    ],
)
def test_an_address_on_this_machines_own_network_is_near(address, own, near):
    assert fetch_page.is_near(address, own) is near


def test_two_older_addresses_written_as_newer_ones_are_not_near_each_other():
    assert fetch_page.is_near("::ffff:93.184.215.14", "::ffff:192.168.1.5") is False


def test_an_older_address_written_as_a_newer_one_is_the_same_address():
    assert fetch_page.is_near("::ffff:93.184.215.14", "93.184.215.14") is True


def test_the_addresses_some_proxies_give_to_every_site_are_the_webs():
    assert fetch_page.is_public("198.18.3.4") is True


@pytest.mark.parametrize(
    "address",
    [
        "http://localhost:8000/x",
        "http://LOCALHOST./x",
        "http://127.0.0.1:8000/x",
        "http://192.168.1.7/x",
        "http://[::1]:8000/x",
        "http://93.184.215.14/x",
        "http://nas/x",
        "http://my-nas2:8080/x",
        "http://app.localhost/x",
        "http://printer.local/x",
        "http://router.lan/x",
        "http://wiki.internal/x",
        "http://box.home.arpa/x",
        "http://shop.test/x",
    ],
)
def test_a_number_or_a_name_only_a_local_network_has_may_be_local(address):
    assert fetch_page.may_be_local(address) is True


@pytest.mark.parametrize(
    "address",
    [
        "http://news.example.org/x",
        "http://localhost.example.org/x",
        "http://127.0.0.1.example.org/x",
        "http://news.example/x",
        "http://mylocalhost.org/x",
        "http://thelocal.example/x",
        "http://2130706433/x",
        "http://0x7f000001/x",
        "http://127.1/x",
        "http://user@news.example.org/x",
    ],
)
def test_any_other_name_may_not_be_local(address):
    assert fetch_page.may_be_local(address) is False


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "address",
    [
        "http://127.0.0.1%x.news.example/x",
        "http://10.0.0.1%2f.news.example/x",
        "http://127.0.0.1%x/x",
        "http://[::1%x.news.example]/x",
    ],
)
def test_a_name_that_only_begins_like_a_number_may_not_be_local(address):
    assert fetch_page.may_be_local(address) is False


def test_a_number_with_the_name_of_a_network_card_may_be_local():
    assert fetch_page.may_be_local("http://[fe80::1%en0]/x") is True
