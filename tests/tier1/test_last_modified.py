"""fetch-page: reading a Last-Modified header as a time in UTC, or as nothing (Settled 14)."""

import pytest

from webtools import fetch_page


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Fri, 25 Dec 2026 14:05:09 GMT", "2026-12-25T14:05:09Z"),
        ("  Fri, 25 Dec 2026 14:05:09 GMT  ", "2026-12-25T14:05:09Z"),
        ("Friday, 25-Dec-26 14:05:09 GMT", "2026-12-25T14:05:09Z"),
        ("Sat, 26 Dec 2026 01:30:00 +0800", "2026-12-25T17:30:00Z"),
    ],
)
def test_a_readable_time_is_given_in_utc(header, expected):
    assert fetch_page.last_modified_of({"last-modified": header}) == expected


def test_no_header_gives_none():
    assert fetch_page.last_modified_of({}) is None


@pytest.mark.parametrize(
    "header",
    [
        "",
        "   ",
        "yesterday",
        "0",
        "-1",
        "2026-12-25T14:05:09Z",
        "Fri, 31 Feb 2026 14:05:09 GMT",
        "Fri, 25 Dec 2026 25:61:00 GMT",
        "Fri, 25 Dec 2026 14:05:09 +9999",
        "Fri, 31 Dec 9999 23:59:59 -0500",
        "\u00b2\u00b2, \u00b2\u00b2 Dec \u00b2 \u00b2:\u00b2",
    ],
)
def test_a_header_that_cannot_be_read_gives_none(header):
    assert fetch_page.last_modified_of({"last-modified": header}) is None


@pytest.mark.parametrize(
    "header",
    ["Fri, 25 Dec 2026 14:05:09", "Fri Dec 25 14:05:09 2026", "Fri, 25 Dec 2026 14:05:09 -0000"],
)
def test_a_time_with_no_zone_gives_none_and_is_not_guessed(header):
    assert fetch_page.last_modified_of({"last-modified": header}) is None


@pytest.mark.parametrize(
    "header",
    [
        "Fri, 25 Dec 2026 1.2.3.4 GMT",
        "Mon, 01 Jan 0001 00:00:00 GMT",
        "Monday, 01-Jan-0001 00:00:00 GMT",
    ],
)
def test_a_malformed_time_and_the_year_1_that_means_no_date_give_none(header):
    assert fetch_page.last_modified_of({"last-modified": header}) is None


def test_a_zone_written_as_0000_is_utc():
    header = "Fri, 25 Dec 2026 14:05:09 +0000"
    assert fetch_page.last_modified_of({"last-modified": header}) == "2026-12-25T14:05:09Z"


@pytest.mark.parametrize(
    "header",
    [
        "Mon Jan  1 00:00:00 0001 GMT",
        "Mon, 01 Jan  0001 00:00:00 GMT",
        "Mon, 01 Jan 1 00:00:00 GMT",
    ],
)
def test_year_1_however_it_is_spelled_gives_none(header):
    assert fetch_page.last_modified_of({"last-modified": header}) is None


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Sun, 06 Nov 94 08:49:37 GMT", "1994-11-06T08:49:37Z"),
        ("Fri, 25 Dec 26 14:05:09 GMT", "2026-12-25T14:05:09Z"),
        ("Mon, 01 Jan 0001 00:00:00 -01 GMT", None),
    ],
)
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_year_of_two_digits_is_told_from_the_year_1(header, expected):
    assert fetch_page.last_modified_of({"last-modified": header}) == expected


def test_year_1_after_the_time_gives_none():
    header = "Mon Jan 01 00:00:00 0001 GMT"
    assert fetch_page.last_modified_of({"last-modified": header}) is None
