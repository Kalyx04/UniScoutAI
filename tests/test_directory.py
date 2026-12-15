from uniscout.pipeline import directory
from uniscout.pipeline.links import site_key


class Page:
    def __init__(self, url, html):
        self.url, self.content = url, html.encode()


class FakeCrawler:
    pages = {
        "https://www.uni.example.pl/": '<a href="https://study.uni.example.pl/en/">Study</a>'
                                       '<a href="/news/computer-science-day">News</a>',
        "https://study.uni.example.pl/en/": '<title>Master programmes</title>'
                                            '<a href="/en/computer-science">Computer Science</a>'
                                            '<a href="/en/bsc-data-science">BSc Data Science</a>'
                                            '<a href="https://other.org/informatics">Informatics course</a>',
    }

    def fetch(self, url):
        return Page(url, self.pages[url]) if url in self.pages else None


def test_scan_follows_subdomains_and_finds_masters():
    uni = {"name": "X", "website": "https://www.uni.example.pl/"}
    out = directory.scan_university(uni, crawler=FakeCrawler())
    assert out["status"] == directory.MASTER_FOUND
    assert out["study_url"] == "https://study.uni.example.pl/en/"
    assert [(p["url"], p["level"]) for p in out["programmes"]] == [
        ("https://study.uni.example.pl/en/computer-science", "master"),
        ("https://study.uni.example.pl/en/bsc-data-science", "bachelor")]


def test_unreachable_university_is_kept():
    out = directory.scan_university({"name": "Y", "website": "https://gone.pl/"},
                                    crawler=FakeCrawler())
    assert out["name"] == "Y" and out["status"] == directory.UNREACHABLE


def test_universities_on_city_domains_stay_separate():
    assert site_key("p.lodz.pl") != site_key("www.uni.lodz.pl")
