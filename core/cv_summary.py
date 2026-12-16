"""core/cv_summary.py — the "What changed" summary of a version, built from review.json (spec 054).

Pure: no I/O, no logging, no import of the agent. The summary is user-space document data: it is
stored on the version row and served to the owner, never logged. It never carries the owner's
identity, contact block or photo (review.json has none of them).

T030 stores the minimal summary; the full builder arrives with T043/T044.
"""
from __future__ import annotations


def build_summary(review: dict, master_version: int | None) -> dict:
    """A JSON-serialisable summary for one version."""
    review = review or {}
    return {
        "master_version": master_version,
        "contact_profile": review.get("contact_profile"),
    }
