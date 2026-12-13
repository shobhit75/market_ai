"""Transparent, rule-based lead scoring. Every point comes with a reason you can read."""

from __future__ import annotations

from ingestion.lead import Lead


def score_lead(lead: Lead) -> tuple[int, list[str]]:
    """Return a 0-100 score and the reasons behind it."""
    points = 0
    reasons: list[str] = []

    def add(amount: int, reason: str) -> None:
        nonlocal points
        points += amount
        reasons.append(f"+{amount} {reason}")

    if lead.emails:
        add(25, "role-based business email published")
    if lead.phones:
        add(10, "phone number published")
    if lead.address:
        add(5, "street address published")
    if lead.keywords_matched:
        add(
            min(30, 10 * len(lead.keywords_matched)), f"matches: {', '.join(lead.keywords_matched)}"
        )
    if lead.signals.get("pricing_page"):
        add(10, "sells openly (pricing page)")
    if lead.signals.get("careers_page"):
        add(10, "hiring (careers page), a growth signal")
    if lead.signals.get("online_store"):
        add(5, "runs an online store")
    if lead.signals.get("contact_form"):
        add(5, "has a contact form")
    if len(lead.social) >= 2:
        add(5, "active on several social networks")
    if lead.technologies:
        add(5, f"modern stack: {', '.join(lead.technologies[:3])}")
    return min(points, 100), reasons


def apply_score(lead: Lead) -> Lead:
    lead.score, lead.score_reasons = score_lead(lead)
    return lead


__all__ = ["apply_score", "score_lead"]
