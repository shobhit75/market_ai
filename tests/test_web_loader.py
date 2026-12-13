import pytest
from ingestion import web_loader
from ingestion.web_loader import FetchError, PoliteFetcher


class FakeResponse:
    def __init__(self, status=200, text="", headers=None, encoding="utf-8"):
        self.status_code = status
        self.text = text
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}
        self.encoding = encoding
        self._body = text.encode(encoding)

    def iter_content(self, chunk_size=1):
        for start in range(0, len(self._body), chunk_size):
            yield self._body[start : start + chunk_size]

    def close(self):
        pass


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.headers = {}
        self.requested = []

    def get(self, url, **kwargs):
        self.requested.append(url)
        return self.routes[url]


@pytest.fixture(autouse=True)
def public_hosts(monkeypatch):
    monkeypatch.setattr(web_loader, "is_public_host", lambda host: host != "internal.test")
    monkeypatch.setattr(web_loader.time, "sleep", lambda seconds: None)


def make(routes):
    return PoliteFetcher(delay_seconds=0, session=FakeSession(routes))


def test_fetches_html_when_robots_allows():
    fetcher = make(
        {
            "https://a.test/robots.txt": FakeResponse(404),
            "https://a.test/": FakeResponse(text="<p>hello</p>"),
        }
    )
    assert fetcher.get("https://a.test/") == "<p>hello</p>"


def test_robots_disallow_blocks_fetch():
    robots = "User-agent: *\nDisallow: /private"
    fetcher = make({"https://a.test/robots.txt": FakeResponse(200, robots)})
    with pytest.raises(FetchError, match="robots.txt"):
        fetcher.get("https://a.test/private/page")
    assert "https://a.test/private/page" not in fetcher.session.requested


def test_unreachable_robots_means_stay_away():
    fetcher = make({"https://a.test/robots.txt": FakeResponse(503)})
    with pytest.raises(FetchError, match="robots.txt"):
        fetcher.get("https://a.test/")


def test_non_public_hosts_and_bad_schemes_are_refused():
    fetcher = make({})
    with pytest.raises(FetchError, match="non-public"):
        fetcher.get("http://internal.test/admin")
    with pytest.raises(FetchError, match="Unsupported"):
        fetcher.get("file:///etc/passwd")


def test_redirect_to_non_public_host_is_refused():
    fetcher = make(
        {
            "https://a.test/robots.txt": FakeResponse(404),
            "https://a.test/": FakeResponse(302, headers={"Location": "http://internal.test/x"}),
        }
    )
    with pytest.raises(FetchError, match="non-public"):
        fetcher.get("https://a.test/")


def test_non_html_and_errors_raise():
    fetcher = make(
        {
            "https://a.test/robots.txt": FakeResponse(404),
            "https://a.test/file.pdf": FakeResponse(headers={"Content-Type": "application/pdf"}),
            "https://a.test/missing": FakeResponse(404),
        }
    )
    with pytest.raises(FetchError, match="Not an HTML"):
        fetcher.get("https://a.test/file.pdf")
    with pytest.raises(FetchError, match="HTTP 404"):
        fetcher.get("https://a.test/missing")


def test_crawl_delay_from_robots_is_respected(monkeypatch):
    sleeps = []
    monkeypatch.setattr(web_loader.time, "sleep", sleeps.append)
    fetcher = make(
        {
            "https://a.test/robots.txt": FakeResponse(200, "User-agent: *\nCrawl-delay: 5"),
            "https://a.test/": FakeResponse(text="one"),
            "https://a.test/two": FakeResponse(text="two"),
        }
    )
    fetcher.get("https://a.test/")
    fetcher.get("https://a.test/two")
    assert sleeps and sleeps[0] > 0
