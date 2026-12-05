"""core/transitions.py — the job status transition graph (spec 047).

The single source of truth for which status follows which. Each edge is either
**offered** (shown in the app) or **system** (accepted by `PUT /status` for the
cv_agent and the tracker, but hidden from the UI). `web/` holds no copy of this
graph (Principle IV).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Transition:
    status: str
    kind: str            # "lifecycle" (dated event) | "plain"
    offered: bool        # shown in the app vs system-only
    requires_date: bool
    requires_reason: bool
    label: str


def _plain(target: str, *, offered: bool = True, reason: bool = False,
           label: str | None = None) -> Transition:
    return Transition(target, "plain", offered, False, reason, label or target)


def _lifecycle(target: str, *, label: str | None = None) -> Transition:
    return Transition(target, "lifecycle", True, True, False, label or target)


# v2 graph (cto B1 + PO decisions). "reopen" edges and offer→archived are kept;
# lifecycle moves are not undoable in R1.
TRANSITIONS: dict[str, list[Transition]] = {
    "new": [
        _plain("queued", label="To prepare"),
        _lifecycle("applied", label="Applied"),
        _plain("archived", reason=True, label="Archive"),
        _plain("ready", offered=False),       # cv_agent approve
        _plain("expired", offered=False),     # tracker Expire
    ],
    "queued": [
        _lifecycle("applied", label="Applied"),
        _plain("archived", reason=True, label="Archive"),
        _plain("new", label="Back to feed"),
        _plain("ready", offered=False),
        _plain("expired", offered=False),
    ],
    "ready": [
        _lifecycle("applied", label="Applied"),
        _plain("archived", reason=True, label="Archive"),
        _plain("queued", label="To prepare"),
        _plain("expired", offered=False),
    ],
    "applied": [
        _lifecycle("interviewing"),
        _lifecycle("offer"),
        _lifecycle("rejected"),
        _lifecycle("withdrawn"),
        _plain("archived", reason=True, label="Archive"),
    ],
    "interviewing": [
        _lifecycle("offer"),
        _lifecycle("rejected"),
        _lifecycle("withdrawn"),
        _plain("archived", reason=True, label="Archive"),
    ],
    "offer": [
        _lifecycle("rejected"),
        _lifecycle("withdrawn"),
        _plain("archived", reason=True, label="Archive"),
    ],
    "rejected": [
        _plain("new", label="Re-open"),
        _plain("archived", reason=True, label="Archive"),
    ],
    "withdrawn": [
        _plain("new", label="Re-open"),
        _plain("archived", reason=True, label="Archive"),
    ],
    "archived": [
        _plain("new", label="Un-archive"),
    ],
    "expired": [
        _plain("new", label="Re-open"),
        _plain("archived", reason=True, label="Archive"),
    ],
}


def _edges(status: str | None) -> list[Transition]:
    return TRANSITIONS.get(status if status is not None else "new", [])


def is_allowed(current: str | None, target: str) -> bool:
    """True when the edge is on the graph, or it's a same-status no-op."""
    if current == target:
        return True
    return any(t.status == target for t in _edges(current))


def allowed_next_statuses(current: str | None) -> list[Transition]:
    """The offered (user-facing) edges for a status, in graph order."""
    return [t for t in _edges(current) if t.offered]
