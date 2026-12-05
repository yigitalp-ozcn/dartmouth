"""Shared page-instance boundaries for ingestion, timelines and maintenance.

Callers supply events chronologically (timestamp then database id). An explicit
tracker id survives out-of-order batches; legacy events use the preceding page
view and never merge two visits to the same URL.
"""
import math


def instance_keys(events: list[dict]) -> list[str | None]:
    current = None
    path = None
    keys = []
    for index, event in enumerate(events):
        explicit = (event.get("props") or {}).get("page_view_id")
        explicit = explicit if isinstance(explicit, str) and explicit.strip() else None
        if event["type"] == "page_view":
            current = "id:" + explicit if explicit else "legacy:" + str(event.get("id", index))
            path = event.get("path")
        # Without a matching preceding page view the legacy boundary is unknown.
        keys.append("id:" + explicit if explicit else current if event.get("path") == path else None)
    return keys


def scroll_depth(event: dict) -> int | None:
    value = event.get("scroll_pct")
    if value is None:
        value = (event.get("props") or {}).get("scroll_pct")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, min(100, round(value)))
    return None


def canonical_timeline(events: list[dict]) -> list[dict]:
    """Retain the earliest occurrence of the maximum depth for each instance.

    Unknown legacy boundaries remain visible rather than silently combining
    potentially unrelated page visits.
    """
    keys = instance_keys(events)
    maxima = {}
    for index, (event, key) in enumerate(zip(events, keys)):
        if event["type"] != "scroll" or key is None:
            continue
        depth = scroll_depth(event)
        if depth is not None and (key not in maxima or depth > maxima[key][0]):
            maxima[key] = (depth, index)
    return [event for index, (event, key) in enumerate(zip(events, keys))
            if event["type"] != "scroll" or key is None or key not in maxima or maxima[key][1] == index]
