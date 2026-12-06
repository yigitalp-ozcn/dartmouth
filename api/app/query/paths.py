"""Path exploration (metrics.md, "Path exploration"): the pages sessions visit after (or before) an anchor, as a tree."""
from ..db import fetchall
from .core import BadQuery, Filters, get_steps, goal_sql, low, primary_goal, where

MAX_BRANCHES = 5
START_KINDS = ("session", "page", "event", "step")
DIRECTIONS = ("forward", "backward")
GROUPS = ("exact", "first_segment")
OTHER = "Diğer"


def group_path(p: str | None, group: str) -> str:
    p = p or "/"
    if group != "first_segment" or p == "/":
        return p
    seg = p.strip("/").split("/", 1)[0]
    return f"/{seg}/*" if "/" in p.strip("/") or p.endswith("/*") else f"/{seg}"


def _page_cond(start: str, group: str, params: dict) -> str:
    """SQL condition on events e2 for a page view of `start` (grouped like the tree)."""
    g = group_path(start, group)
    if group == "first_segment" and g.endswith("/*"):
        params["pseg"] = g[:-2]
        return "e2.type='page_view' AND starts_with(e2.path, %(pseg)s || '/') AND length(e2.path) > length(%(pseg)s) + 1"
    params["ppath"] = g
    return "e2.type='page_view' AND e2.path=%(ppath)s"


def check(start_kind: str, start: str | None, direction: str, steps: int, group: str) -> None:
    if start_kind not in START_KINDS:
        raise BadQuery("start_kind must be session|page|event|step")
    if direction not in DIRECTIONS:
        raise BadQuery("direction must be forward|backward")
    if group not in GROUPS:
        raise BadQuery("group must be exact|first_segment")
    if not 1 <= int(steps) <= 5:
        raise BadQuery("steps must be 1-5")
    if start_kind in ("page", "event", "step") and not (start or "").strip():
        raise BadQuery("start is required for page, event and step")


def _step_anchor(site: str, key: str, params: dict) -> tuple[str, str | None, str]:
    """A funnel step as the anchor, with the step's own match (core.step_sql), so the root equals the step's funnel
    count: (start_kind to continue with, anchor SQL on events e2, root label). The landing step (kind `session`)
    continues as `session`: session start going forward, the goal going backward."""
    st = next((x for x in get_steps(site) if x["key"] == key), None)
    if st is None:
        raise BadQuery("unknown funnel step")
    if st["kind"] == "session" or not st.get("match"):
        return "session", None, "Oturum başı"
    params["astep"] = st["match"]
    if st["kind"] == "page":
        return "step", "e2.type='page_view' AND starts_with(e2.path, %(astep)s)", st["name"]
    return "step", "e2.type=%(astep)s", st["name"]


def _sequences(f: Filters, start_kind: str, start: str | None, direction: str, group: str) -> tuple[list[tuple], str]:
    """[(session_id, goal_hit, steps[list of grouped paths])], root label."""
    f = f.resolved()
    goal = primary_goal(f.site, f.goal_id)
    params: dict = {}
    w = where(f, params)
    g = goal_sql(goal, params)
    anchor, label = None, "Oturum başı"
    if start_kind == "step":
        start_kind, anchor, label = _step_anchor(f.site, start, params)
    if start_kind == "page":
        anchor, label = _page_cond(start, group, params), group_path(start, group)
    elif start_kind == "event":
        params["aev"] = start
        anchor, label = "e2.type=%(aev)s", start
    elif start_kind == "session" and direction == "backward":
        if not goal:
            raise BadQuery("no goal to go back from")
        params["agm"] = goal["match"]
        anchor = ("e2.type='page_view' AND starts_with(e2.path, %(agm)s)" if goal["kind"] == "page"
                  else "e2.type=%(agm)s")
        label = goal["name"]
    a_sql = f"(SELECT min(e2.ts) FROM events e2 WHERE e2.session_id=s.id AND {anchor})" if anchor else "NULL::timestamptz"
    rows = fetchall(
        f"WITH ss AS (SELECT s.id, ({g}) AS g, {a_sql} AS a_ts FROM sessions s WHERE {w}) "
        "SELECT ss.id, ss.g, ss.a_ts, array_agg(e.path ORDER BY e.ts, e.id) AS paths, array_agg(e.ts ORDER BY e.ts, e.id) AS tss "
        "FROM ss JOIN events e ON e.session_id=ss.id AND e.type='page_view' "
        + ("WHERE ss.a_ts IS NOT NULL " if anchor else "") + "GROUP BY ss.id, ss.g, ss.a_ts ORDER BY ss.id", params)
    out = []
    for r in rows:
        raw = [(group_path(p, group), t) for p, t in zip(r["paths"], r["tss"])]
        a = r["a_ts"]
        if direction == "backward":
            seq = _collapse([p for p, t in raw if t <= a])[::-1]
            if not seq:
                continue
        elif start_kind == "session":
            seq = _collapse([p for p, _ in raw])
        elif start_kind == "page":
            seq = _collapse([p for p, t in raw if t > a], after=label)
        else:
            before = [p for p, t in raw if t <= a]
            seq = _collapse([p for p, t in raw if t > a], after=before[-1] if before else None)
        out.append((r["id"], bool(r["g"]), seq))
    return out, label


def _collapse(paths: list[str], after: str | None = None) -> list[str]:
    """Consecutive equal paths are one step; a leading run equal to `after` (the anchor's page) is dropped."""
    out: list[str] = []
    last = after
    for p in paths:
        if p != last:
            out.append(p)
        last = p
    return out


def _node(path: str, items: list[tuple], depth: int, steps: int, other: bool = False) -> dict:
    n = len(items)
    gs = sum(1 for _, g, _ in items if g)
    node = {"path": path, "sessions": n, "goal_sessions": gs, "rate": round(gs / n, 4) if n else None,
            "exits": sum(1 for _, _, s in items if len(s) <= depth), "low_data": low(n), "other": other,
            "children": [], "_ids": [sid for sid, _, _ in items]}
    if other or depth >= steps:
        return node
    by: dict[str, list[tuple]] = {}
    for it in items:
        if len(it[2]) > depth:
            by.setdefault(it[2][depth], []).append(it)
    ranked = sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    node["children"] = [_node(p, its, depth + 1, steps) for p, its in ranked[:MAX_BRANCHES]]
    rest = [it for _, its in ranked[MAX_BRANCHES:] for it in its]
    if rest:
        node["children"].append(_node(OTHER, rest, depth + 1, steps, other=True))
    return node


def _strip(node: dict) -> dict:
    return {k: ([_strip(c) for c in v] if k == "children" else v) for k, v in node.items() if k != "_ids"}


def _tree(f: Filters, start_kind: str, start: str | None, direction: str, steps: int, group: str) -> dict:
    check(start_kind, start, direction, steps, group)
    items, label = _sequences(f, start_kind, start, direction, group)
    return _node(label, items, 0, int(steps))


def paths(f: Filters, start_kind: str = "session", start: str | None = None, direction: str = "forward", steps: int = 4,
          group: str = "exact") -> dict:
    root = _tree(f, start_kind, start, direction, steps, group)
    return {"root": _strip(root), "direction": direction, "steps": int(steps), "group": group,
            "anchor": {"kind": start_kind if start_kind != "session" or direction == "forward" else "goal",
                       "start": start if start_kind != "session" else None}}


def path_sessions(f: Filters, spec: dict) -> list[str]:
    """Session ids following one node's path (`seq`; None = the Diğer branch at that level): Oturumlar from Yollar."""
    seq = spec.get("seq") or []
    if not isinstance(seq, list) or len(seq) > 5:
        raise BadQuery("seq must be a list of at most 5 paths")
    node = _tree(f, spec.get("start_kind") or "session", spec.get("start"), spec.get("direction") or "forward",
                 max(len(seq), 1), spec.get("group") or "exact")
    for p in seq:
        nxt = next((c for c in node["children"] if (c["other"] if p is None else (not c["other"] and c["path"] == p))), None)
        if nxt is None:
            return []
        node = nxt
    return node["_ids"]
