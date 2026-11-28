"""The suite-wide guard for L1: no test reaches anything but 127.0.0.1."""

import socket

import pytest


def test_looking_up_a_name_that_is_not_local_is_refused_by_the_guard(network_guard):
    network_guard.expect("example.invalid")
    with pytest.raises(socket.gaierror) as caught:
        socket.getaddrinfo("example.invalid", 80)
    assert "test guard" in str(caught.value)


def test_connecting_to_an_address_that_is_not_loopback_is_refused_by_the_guard(network_guard):
    network_guard.expect("192.0.2.1")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(ConnectionRefusedError) as caught:
            sock.connect(("192.0.2.1", 80))
    finally:
        sock.close()
    assert "test guard" in str(caught.value)


def test_loopback_lookups_are_allowed():
    assert socket.getaddrinfo("127.0.0.1", 80)[0][4][0] == "127.0.0.1"
