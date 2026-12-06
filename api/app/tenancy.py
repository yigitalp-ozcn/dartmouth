"""Site isolation for account sessions (api.md, "Site isolation").

Every /api/* request names its site in one of three places: the `site` query parameter, the `site_id` path
parameter, or `site` in a JSON body. An account may use only sites it owns and sample sites; any other site answers
404, exactly like a site that does not exist. Sample sites are read-only for accounts, apart from the read-like POSTs
below. The admin (PANEL_PASSWORD) and open development mode see every site.

Applied once for the whole app (main.py), so a new route is covered without opting in.
"""
import json
import re

from fastapi import HTTPException, Request

from .auth import OPEN_API, principal
from .db import fetchone

# POSTs that only read site data (the agent's answers, report queries, session summaries) stay open on samples.
SAMPLE_READ_POSTS = ("/api/agent/chat", "/api/agent/investigate", "/api/query")
SAMPLE_READ_POST_RE = re.compile(r"^/api/sessions/[^/]+/summary$")


def site_ids(request: Request, body: bytes | None) -> set[str]:
    ids = set(request.query_params.getlist("site"))
    if "site_id" in request.path_params:
        ids.add(str(request.path_params["site_id"]))
    if body:
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("site"), str):
            ids.add(data["site"])
    return ids


def _read_only(request: Request) -> bool:
    path = request.url.path
    return request.method in ("GET", "HEAD") or path in SAMPLE_READ_POSTS or bool(SAMPLE_READ_POST_RE.match(path))


async def require_site_access(request: Request) -> None:
    path = request.url.path
    if not path.startswith("/api/") or path.startswith(OPEN_API):
        return
    p = principal(request)
    if p is None or p.sees_all:
        return  # PanelAuth already answered 401 for a missing session
    body = None
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and "json" in request.headers.get("content-type", ""):
        body = await request.body()  # cached by Starlette: the route still parses it
    for sid in site_ids(request, body):
        row = fetchone("SELECT owner_user_id, is_sample FROM sites WHERE id=%(i)s", {"i": sid})
        if not row or (row["owner_user_id"] != p.user_id and not row["is_sample"]):
            raise HTTPException(404, f"site '{sid}' not found")
        if row["owner_user_id"] != p.user_id and not _read_only(request):
            raise HTTPException(403, "Örnek site salt okunur.")
