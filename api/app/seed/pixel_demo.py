"""Sample Pixel and Conversions API data for the demo site (contracts/sample-scenario.md, "Pixel and Conversions API").

Derived from the seeded synthetic sessions with its own random stream (seed 4040), so the sessions and events above
keep their numbers; the 90-day history's sessions (sample-scenario.md, "90-day history") come after the last 28 days'
sessions in the stream, so those keep their numbers too, and the knitwear checkout and the double Purchase start on
their story day. Never talks to Meta: the sample Pixel has no token and the CAPI rows are previews built by the
same payload code as a real site's."""
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from ..meta import capi
from .gen import AD4, AD4_DOUBLE_FROM, HIST_PREFIX, SITE, TRIKO_PIXEL_FROM

UTC = timezone.utc
PIXEL_ID = "100000000000777"
PIXEL_NAME = "Lina Studio Pixel"
SEED = 4040
SAFARI_BLOCKED = 0.25
CAPI_DAYS = 14
UA = {"Safari": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                "Version/18.1 Mobile/15E148 Safari/604.1",
      "Chrome": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"}
NO_PIXEL_PATHS = ("/checkout", "/thanks")   # the knitwear checkout path (sample-scenario.md)


def _id(*parts) -> str:
    return "pc-" + hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:20]


def seed_pixel(c, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    rng = random.Random(SEED)
    c.execute("DELETE FROM meta_pixels WHERE site_id=%s", (SITE,))
    c.execute("INSERT INTO meta_pixels (site_id,id,account_id,name,last_fired_time,is_selected) "
              "VALUES (%s,%s,'100000000000001',%s,%s,true)", (SITE, PIXEL_ID, PIXEL_NAME, now))
    c.execute("INSERT INTO capi_config (site_id,pixel_id,enabled,token_encrypted,test_event_code,quality_event) "
              "VALUES (%s,%s,true,NULL,NULL,false) ON CONFLICT (site_id) DO UPDATE SET pixel_id=EXCLUDED.pixel_id, "
              "enabled=true, token_encrypted=NULL, test_event_code=NULL, quality_event=false, updated_at=now()",
              (SITE, PIXEL_ID))
    c.execute("DELETE FROM capi_mappings WHERE site_id=%s", (SITE,))
    for src, ev in capi.DEFAULT_MAPPINGS.items():
        c.execute("INSERT INTO capi_mappings (site_id,source,meta_event,send_capi) VALUES (%s,%s,%s,true)", (SITE, src, ev))
    # outbox rows of synthetic sessions (and orphans) are replaced; real visits keep theirs
    c.execute("DELETE FROM capi_outbox o WHERE o.site_id=%s AND NOT EXISTS (SELECT 1 FROM sessions s WHERE "
              "s.id=o.session_id AND NOT s.is_synthetic)", (SITE,))
    c.execute("DELETE FROM capi_session_ctx x WHERE x.site_id=%s AND NOT EXISTS (SELECT 1 FROM sessions s WHERE "
              "s.id=x.session_id AND NOT s.is_synthetic)", (SITE,))

    sessions = c.execute("SELECT id, visitor_id, started_at, landing_path, browser, ad_id, fbclid, is_bot, is_test "
                         "FROM sessions WHERE site_id=%s AND is_synthetic ORDER BY id LIKE %s, started_at, id",
                         (SITE, HIST_PREFIX + "%")).fetchall()
    mapped = tuple(capi.DEFAULT_MAPPINGS)
    evs: dict[str, list] = {}
    for r in c.execute("SELECT id, session_id, ts, type, path, props FROM events WHERE site_id=%s AND type = ANY(%s) "
                       "AND session_id IN (SELECT id FROM sessions WHERE site_id=%s AND is_synthetic) ORDER BY session_id, ts, id",
                       (SITE, list(mapped), SITE)):
        evs.setdefault(r["session_id"], []).append(r)

    pv_updates, pixel_rows, outbox = [], [], []
    site_meta = {"domain": "lina-studio.example", "consent_mode": "persistent", "currency": "TRY"}
    since = now - timedelta(days=CAPI_DAYS)
    for s in sessions:
        blocked = s["browser"] == "Safari" and rng.random() < SAFARI_BLOCKED
        off = (now.date() - s["started_at"].astimezone(UTC).date()).days
        triko = (s["landing_path"] or "").startswith("/products/triko") and off <= TRIKO_PIXEL_FROM
        double = s["ad_id"] == AD4 and off <= AD4_DOUBLE_FROM
        fbp = f"fb.1.{int(s['started_at'].timestamp() * 1000)}.{rng.getrandbits(31)}"
        fbc = f"fb.1.{int(s['started_at'].timestamp() * 1000)}.{s['fbclid']}" if s["fbclid"] else None
        present_by_pv: dict[str, bool] = {}
        twins: dict[tuple, str] = {}
        for e in evs.get(s["id"], []):
            pv = (e["props"] or {}).get("page_view_id")
            if e["type"] == "page_view":
                present = not (triko and e["path"] in NO_PIXEL_PATHS)
                present_by_pv[pv] = present
                pv_updates.append((Jsonb({"pixel_present": present, "pixel_loaded": present and not blocked}), e["id"]))
            if not present_by_pv.get(pv, True):
                continue       # no fbq on this page: the Pixel saw nothing
            name = capi.DEFAULT_MAPPINGS[e["type"]]
            eid = _id(s["id"], e["id"])
            twins[(e["id"],)] = eid
            fire = [eid] + ([_id(s["id"], e["id"], "dup")] if name == "Purchase" and double else [])
            for k, fid in enumerate(fire):   # the returning-shoppers ad fires Purchase twice (sample-scenario.md)
                pixel_rows.append((SITE, s["id"], s["visitor_id"], e["ts"] + timedelta(milliseconds=300 + 400 * k),
                                   "pixel_event", e["path"], s["ad_id"],
                                   {"event_name": name, "event_id": fid, "custom": False, "page_view_id": pv}))
        if s["is_bot"] or s["is_test"] or s["started_at"] < since:
            continue
        ctx = {"ip": f"203.0.113.{rng.randint(1, 254)}", "ua": UA.get(s["browser"] or "", UA["Chrome"]), "fbp": fbp,
               "fbc": fbc, "consent_ok": True, "persistent": True, "visitor_id": s["visitor_id"],
               "origin": "https://lina-studio.example"}
        for e in evs.get(s["id"], []):
            props = e["props"] or {}
            src = {"path": e["path"]}
            if isinstance(props.get("value"), (int, float)):
                src.update(value=props["value"], currency=props.get("currency") or "TRY")
            row = {"event_name": capi.DEFAULT_MAPPINGS[e["type"]], "event_time": e["ts"], "source": e["type"],
                   "event_id": twins.get((e["id"],)) or _id("capi", s["id"], e["id"]), "payload": {"_src": src}}
            payload, _ = capi.build_payload(row, ctx, site_meta, "TRY")
            sent = e["ts"] + timedelta(seconds=capi.SETTLE_S + rng.uniform(2, 14))
            outbox.append((SITE, "seed-" + str(e["id"]), s["id"], props.get("page_view_id"), e["type"], row["event_name"],
                           row["event_id"], e["ts"], capi.masked(payload), "preview", sent, sent))
    with c.cursor() as cur:
        cur.executemany("UPDATE events SET props = props || %s WHERE id=%s", pv_updates)
    with c.cursor().copy("COPY events (site_id,session_id,visitor_id,ts,type,path,ad_id,props) FROM STDIN") as cp:
        for r in pixel_rows:
            cp.write_row((*r[:7], json.dumps(r[7])))
    with c.cursor().copy("COPY capi_outbox (site_id,source_key,session_id,page_view_id,source,event_name,event_id,"
                         "event_time,payload,status,sent_at,created_at) FROM STDIN") as cp:
        for r in outbox:
            cp.write_row((*r[:8], json.dumps(r[8]), *r[9:]))
    return {"page_views": len(pv_updates), "pixel_events": len(pixel_rows), "capi_preview": len(outbox)}
