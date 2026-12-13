"""Pull business-contact facts out of a single HTML page."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE_CONTEXT_RE = re.compile(
    r"(?:phone|tel|call|mobile|whatsapp|contact)[^\d+]{0,20}(\+?\d[\d\s().-]{8,16}\d)",
    re.IGNORECASE,
)

# Only generic, role-based mailboxes are kept. They are published for business enquiries;
# named personal mailboxes are deliberately left alone.
ROLE_LOCALPARTS = {
    "info", "contact", "sales", "hello", "support", "enquiries", "enquiry", "inquiries",
    "inquiry", "admin", "office", "team", "hr", "careers", "jobs", "press", "media",
    "marketing", "partnerships", "orders", "service", "help", "care", "customercare",
    "business", "bd", "accounts", "billing",
}  # fmt: skip
BAD_EMAIL_DOMAINS = {"example.com", "domain.com", "email.com", "yourdomain.com", "sentry.io"}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")

TECH_SIGNATURES = {
    "Shopify": ("cdn.shopify.com", "myshopify.com"),
    "WordPress": ("wp-content", "wp-includes"),
    "WooCommerce": ("woocommerce",),
    "Wix": ("wixstatic.com", "static.parastorage.com"),
    "Squarespace": ("squarespace.com", "static1.squarespace"),
    "Webflow": ("webflow.com", "assets.website-files.com"),
    "HubSpot": ("hs-scripts.com", "hubspot.com"),
    "Google Analytics": ("googletagmanager.com", "google-analytics.com"),
    "Stripe": ("js.stripe.com",),
    "Razorpay": ("checkout.razorpay.com",),
    "Intercom": ("widget.intercom.io", "intercomcdn.com"),
}

SOCIAL_HOSTS = {
    "linkedin.com": "linkedin",
    "twitter.com": "twitter",
    "x.com": "twitter",
    "facebook.com": "facebook",
    "instagram.com": "instagram",
    "youtube.com": "youtube",
}
SOCIAL_SKIP = ("/share", "/sharer", "/intent", "/dialog", "/plugins")

ORG_TYPES = ("organization", "localbusiness", "corporation", "store", "business", "company")

PAGE_PRIORITY = [
    ("contact", ("contact", "reach-us", "get-in-touch", "enquir")),
    ("about", ("about", "company", "who-we-are", "our-story")),
    ("pricing", ("pricing", "plans", "price")),
    ("careers", ("careers", "jobs", "hiring", "join-us")),
    ("team", ("team", "leadership")),
    ("services", ("services", "products", "solutions", "catalog", "shop")),
]


@dataclass(slots=True)
class PageData:
    name: str = ""
    description: str = ""
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    address: str = ""
    social: dict[str, str] = field(default_factory=dict)
    technologies: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    has_form: bool = False
    text: str = ""


def normalize_seed(raw: str) -> str:
    """Turn ``example.com`` or ``https://example.com/path`` into a clean https origin URL."""
    value = raw.strip()
    if not value:
        raise ValueError("Empty URL.")
    if "://" not in value:
        value = "https://" + value
    parts = urlparse(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"Invalid URL: {raw!r}")
    return f"{parts.scheme}://{parts.netloc}{parts.path or '/'}"


def site_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def same_site(url: str, domain: str) -> bool:
    host = site_domain(url)
    return host == domain or host.endswith("." + domain)


def clean_email(raw: str, domain: str) -> str | None:
    """Return a lowercase role-based mailbox on the company's own domain, else None."""
    email = unquote(raw).strip().strip(".,;:<>()[]\"'").lower()
    if not EMAIL_RE.fullmatch(email) or email.endswith(IMAGE_SUFFIXES):
        return None
    local, _, mail_domain = email.partition("@")
    if mail_domain in BAD_EMAIL_DOMAINS or not (
        mail_domain == domain or mail_domain.endswith("." + domain)
    ):
        return None
    base = re.split(r"[+._-]", local)[0]
    return email if local in ROLE_LOCALPARTS or base in ROLE_LOCALPARTS else None


def _json_ld_items(soup: BeautifulSoup) -> list[dict]:
    items: list[dict] = []

    def walk(node) -> None:
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            items.append(node)
            walk(node.get("@graph", []))

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(script.string or script.get_text() or ""))
        except (ValueError, TypeError):
            continue
    return items


def _is_org(item: dict) -> bool:
    kinds = item.get("@type", [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    return any(isinstance(kind, str) and kind.lower() in ORG_TYPES for kind in kinds)


def _format_address(value) -> str:
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, dict):
        keys = ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
        parts = [str(value[key]) for key in keys if isinstance(value.get(key), (str, int))]
        return ", ".join(part.strip() for part in parts if part.strip())
    return ""


def _social_from(url: str) -> tuple[str, str] | None:
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    network = SOCIAL_HOSTS.get(host)
    if not network or any(marker in parts.path.lower() for marker in SOCIAL_SKIP):
        return None
    if len(parts.path.strip("/")) < 2:
        return None
    return network, url.split("#")[0]


def _clean_title(title: str) -> str:
    first = re.split(r"\s[|–—-]\s", title.strip())[0]
    return " ".join(first.split())[:120]


def extract_page(html: str, url: str, domain: str | None = None) -> PageData:
    """Extract contact and company facts from one page."""
    domain = domain or site_domain(url)
    soup = BeautifulSoup(html, "html.parser")
    data = PageData()
    lowered_html = html.lower()

    data.technologies = [
        tech
        for tech, marks in TECH_SIGNATURES.items()
        if any(mark in lowered_html for mark in marks)
    ]

    emails: dict[str, None] = {}
    phones: dict[str, None] = {}

    def add_email(raw: str) -> None:
        cleaned = clean_email(raw, domain)
        if cleaned:
            emails[cleaned] = None

    def add_phone(raw: str, minimum_digits: int) -> None:
        digits = re.sub(r"\D", "", raw)
        if minimum_digits <= len(digits) <= 15:
            phones[" ".join(raw.split())] = None

    for item in _json_ld_items(soup):
        if not _is_org(item):
            continue
        data.name = data.name or str(item.get("name") or "").strip()
        data.description = data.description or " ".join(str(item.get("description") or "").split())
        data.address = data.address or _format_address(item.get("address"))
        if item.get("email"):
            add_email(str(item["email"]).replace("mailto:", ""))
        if item.get("telephone"):
            add_phone(str(item["telephone"]), 7)
        same_as = item.get("sameAs", [])
        for link in [same_as] if isinstance(same_as, str) else same_as:
            social = _social_from(str(link))
            if social:
                data.social.setdefault(*social)

    if not data.name:
        site_meta = soup.find("meta", property="og:site_name")
        if site_meta and site_meta.get("content"):
            data.name = " ".join(str(site_meta["content"]).split())
        elif soup.title and soup.title.string:
            data.name = _clean_title(soup.title.string)
    if not data.description:
        for attrs in ({"name": "description"}, {"property": "og:description"}):
            meta = soup.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                data.description = " ".join(str(meta["content"]).split())[:400]
                break

    links: dict[str, None] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        lowered = href.lower()
        if lowered.startswith("mailto:"):
            add_email(href[7:].split("?")[0])
        elif lowered.startswith("tel:"):
            add_phone(unquote(href[4:]), 7)
        elif lowered.startswith(("javascript:", "#", "data:")):
            continue
        else:
            absolute = urljoin(url, href).split("#")[0]
            social = _social_from(absolute)
            if social:
                data.social.setdefault(*social)
            elif absolute.startswith(("http://", "https://")) and same_site(absolute, domain):
                links[absolute] = None
    data.links = list(links)
    data.has_form = any(
        form.find(["textarea", "input"]) is not None for form in soup.find_all("form")
    )

    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    data.text = text[:30000]
    for match in EMAIL_RE.findall(text):
        add_email(match)
    for match in PHONE_CONTEXT_RE.findall(text):
        add_phone(match, 10)

    data.emails = list(emails)
    data.phones = list(phones)
    return data


def candidate_pages(links: list[str], limit: int) -> list[str]:
    """Pick the few same-site pages most likely to hold contact and buying signals."""
    chosen: list[str] = []
    seen_paths: set[str] = set()
    for _, markers in PAGE_PRIORITY:
        for link in links:
            path = urlparse(link).path.lower().rstrip("/")
            if not path or path in seen_paths or link in chosen:
                continue
            if any(marker in path for marker in markers):
                chosen.append(link)
                seen_paths.add(path)
                break
        if len(chosen) >= limit:
            break
    return chosen[:limit]


def detect_signals(links: list[str]) -> dict[str, bool]:
    """Buying and growth hints visible from link paths alone."""
    paths = [urlparse(link).path.lower() for link in links]

    def has(*markers: str) -> bool:
        return any(marker in path for path in paths for marker in markers)

    return {
        "pricing_page": has("pricing", "plans"),
        "careers_page": has("careers", "jobs", "hiring"),
        "blog": has("blog", "news", "insights"),
        "online_store": has("/shop", "/cart", "/checkout", "/products"),
    }


__all__ = [
    "PageData",
    "candidate_pages",
    "clean_email",
    "detect_signals",
    "extract_page",
    "normalize_seed",
    "same_site",
    "site_domain",
]
