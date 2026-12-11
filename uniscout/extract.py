
from urllib.parse import urlparse


BASE_TERMS = [
    "computer science",
    "artificial intelligence",
    "data science",
    "machine learning",
    "software engineering",
    "computer vision",
    "cybersecurity",
    "robotics",
    "master of science",
    "msc",
    "master's",
    "master degree",
    "master programme",
    "master program"
]


ADMISSION_TERMS = [
    "admission",
    "application",
    "entry requirements",
    "how to apply"
]


DEGREE_TERMS = [
    "master",
    "msc",
    "graduate",
    "postgraduate",
    "second cycle"
]


def domain_of(url):

    return (
        urlparse(url)
        .netloc
        .lower()
        .removeprefix("www.")
    )


def score_page(url, title, text, profile):

    haystack = (
        f"{url} {title} {text[:20000]}"
    ).lower()

    subject_terms = [
        term.lower()
        for term in profile.get(
            "subject_keywords",
            BASE_TERMS
        )
    ]

    matched_subjects = [
        term
        for term in subject_terms
        if term in haystack
    ]

    matched_degree = [
        term
        for term in DEGREE_TERMS
        if term in haystack
    ]

    matched_admission = [
        term
        for term in ADMISSION_TERMS
        if term in haystack
    ]

    score = min(
        6,
        len(matched_subjects) * 2
    )

    score += min(
        2,
        len(matched_degree)
    )

    if matched_admission:
        score += 1

    if any(
        term in (url + " " + title).lower()
        for term in (
            "programme",
            "program",
            "course",
            "study"
        )
    ):
        score += 1

    terms = (
        matched_subjects +
        matched_degree +
        matched_admission
    )

    return score, terms


def is_candidate(url, title, text, profile):

    return score_page(
        url,
        title,
        text,
        profile
    )
