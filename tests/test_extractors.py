from ingestion.extractors import (
    candidate_pages,
    clean_email,
    detect_signals,
    extract_page,
    normalize_seed,
)

HOME = """
<html><head>
<title>Acme Supplies | Wholesale tools</title>
<meta name="description" content="Bulk hardware for contractors.">
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"LocalBusiness","name":"Acme Supplies Pvt Ltd",
 "telephone":"+91 98765 43210",
 "address":{"streetAddress":"12 Market Rd","addressLocality":"Indore","addressCountry":"IN"},
 "sameAs":["https://www.linkedin.com/company/acme-supplies"]}
</script>
<script src="https://cdn.shopify.com/s/files/app.js"></script>
</head><body>
<a href="/contact">Contact</a><a href="/pricing">Pricing</a><a href="/careers">Careers</a>
<a href="mailto:sales@acme.com?subject=hi">Email sales</a>
<a href="mailto:ravi.kumar@acme.com">Ravi</a>
<a href="https://twitter.com/intent/tweet?text=x">Share</a>
<a href="https://facebook.com/acmesupplies">Facebook</a>
<p>Support: support@acme.com. Partner: hello@partner.org. logo@2x.png</p>
<form><input name="email"><textarea name="msg"></textarea></form>
</body></html>
"""


def test_extract_page_collects_business_facts():
    page = extract_page(HOME, "https://www.acme.com/")
    assert page.name == "Acme Supplies Pvt Ltd"
    assert page.description == "Bulk hardware for contractors."
    assert page.address == "12 Market Rd, Indore, IN"
    assert page.phones == ["+91 98765 43210"]
    assert set(page.emails) == {"sales@acme.com", "support@acme.com"}
    assert page.social == {
        "linkedin": "https://www.linkedin.com/company/acme-supplies",
        "facebook": "https://facebook.com/acmesupplies",
    }
    assert "Shopify" in page.technologies
    assert page.has_form is True
    assert "https://www.acme.com/pricing" in page.links


def test_personal_and_third_party_emails_are_dropped():
    assert clean_email("ravi.kumar@acme.com", "acme.com") is None
    assert clean_email("hello@partner.org", "acme.com") is None
    assert clean_email("Info@Acme.com", "acme.com") == "info@acme.com"
    assert clean_email("sales.india@acme.com", "acme.com") == "sales.india@acme.com"
    assert clean_email("logo@2x.png", "2x.png") is None


def test_title_is_used_when_no_structured_name():
    page = extract_page("<title>Zed Foods – Home</title><p>hi</p>", "https://zed.in/")
    assert page.name == "Zed Foods"


def test_candidate_pages_prioritize_contact_and_dedupe():
    links = [
        "https://acme.com/blog/post-1",
        "https://acme.com/about-us",
        "https://acme.com/contact",
        "https://acme.com/contact/",
        "https://acme.com/pricing",
    ]
    assert candidate_pages(links, 2) == ["https://acme.com/contact", "https://acme.com/about-us"]


def test_detect_signals_reads_link_paths():
    signals = detect_signals(["https://acme.com/pricing", "https://acme.com/careers/open"])
    assert signals["pricing_page"] and signals["careers_page"]
    assert not signals["online_store"]


def test_normalize_seed():
    assert normalize_seed("acme.com") == "https://acme.com/"
    assert normalize_seed(" http://acme.com/shop ") == "http://acme.com/shop"
    for bad in ("", "ftp://acme.com", "https://"):
        try:
            normalize_seed(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} should be rejected")
