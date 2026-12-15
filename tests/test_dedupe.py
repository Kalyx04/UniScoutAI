from uniscout.pipeline.links import clean_url, select_links, spread_by_university


def test_clean_url_drops_noise_but_keeps_real_queries():
    assert clean_url("https://a.ac.uk/x/?addCourse=1#top") == "https://a.ac.uk/x/"
    assert clean_url("https://a.ac.uk/s?search=cs") == "https://a.ac.uk/s?search=cs"


def test_spread_takes_turns_between_universities():
    rows = ["https://www.a.edu/msc/one", "https://www.a.edu/msc/two",
            "https://www.a.edu/msc/one/admission", "https://www.b.edu/msc/three"]
    assert spread_by_university(rows, 4) == [
        "https://www.a.edu/msc/one", "https://www.b.edu/msc/three",
        "https://www.a.edu/msc/two"]


def test_doctoral_pages_are_not_followed():
    links = [{"url": "https://a.ac.uk/apply/postgraduate-doctoral/entry-requirements/",
              "text": "Entry requirements"}]
    assert select_links(links, "https://a.ac.uk/msc") == []
