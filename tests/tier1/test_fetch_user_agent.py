"""fetch-page: a named User-Agent for Wikimedia's sites, the browser one elsewhere (Settled 12)."""

import pytest

from webtools.fetch_page import NAMED_AGENT, USER_AGENT, user_agent_for


def test_the_named_agent_names_the_tool_and_its_public_repository():
    assert NAMED_AGENT == "web-tools-fetch-page/1 (https://github.com/douglassquirrel/web-tools)"


@pytest.mark.parametrize(
    "url",
    [
        "https://en.wikipedia.org/wiki/Harbour",
        "https://wikipedia.org/",
        "https://EN.M.Wikipedia.ORG/wiki/X",
        "https://upload.wikimedia.org/a.png",
        "https://en.wiktionary.org/wiki/x",
        "https://www.wikidata.org/wiki/Q1",
        "https://en.wikiquote.org/",
        "https://en.wikibooks.org/",
        "https://en.wikisource.org/",
        "https://en.wikinews.org/",
        "https://en.wikiversity.org/",
        "https://en.wikivoyage.org/",
        "https://www.mediawiki.org/",
    ],
)
def test_wikimedias_sites_get_the_named_agent(url):
    assert user_agent_for(url) == NAMED_AGENT


@pytest.mark.parametrize(
    "url",
    [
        "https://news.example.test/story",
        "https://notwikipedia.org/",
        "https://wikipedia.org.example.test/",
        "https://example.test/wikipedia.org",
    ],
)
def test_every_other_site_gets_the_browser_like_agent(url):
    assert user_agent_for(url) == USER_AGENT
    assert "Mozilla/5.0" in USER_AGENT
