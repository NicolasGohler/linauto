"""Accented / percent-encoded LinkedIn slugs must survive import whole."""
from releasi.campaign.importer import linkedin_slug_key, normalize_linkedin_url
from releasi.safety.suppression import norm_url

CANON = "https://www.linkedin.com/in/sébastien-gachen"


def test_percent_encoded_slug_is_decoded_not_truncated():
    for raw in (
        "https://www.linkedin.com/in/s%c3%a9bastien-gachen",
        "http://linkedin.com/in/S%C3%A9bastien-Gachen/",
        "linkedin.com/in/sébastien-gachen?utm=x",
        "https://www.linkedin.com/in/sébastien-gachen/overlay/contact-info/",
        " www.linkedin.com/in/s%C3%A9bastien-gachen, ",
    ):
        assert normalize_linkedin_url(raw) == CANON, raw


def test_ascii_slugs_unchanged():
    assert normalize_linkedin_url("https://www.linkedin.com/in/John-Doe-123/") == \
        "https://www.linkedin.com/in/john-doe-123"
    assert normalize_linkedin_url("https://example.com/john") is None
    assert normalize_linkedin_url("") is None


def test_slug_key_matches_page_href_and_stored_url():
    href = "https://www.linkedin.com/in/s%C3%A9bastien-gachen/"
    assert linkedin_slug_key(href) == linkedin_slug_key(CANON) == "/in/sébastien-gachen"
    assert linkedin_slug_key("/in/andr%C3%A9-didelot-4b1a782") == "/in/andré-didelot-4b1a782"
    assert linkedin_slug_key(None) == "" and linkedin_slug_key("https://x.com/a") == ""


def test_suppression_norm_decodes():
    assert norm_url("https://www.linkedin.com/in/s%C3%A9bastien-gachen/") == norm_url(CANON)
