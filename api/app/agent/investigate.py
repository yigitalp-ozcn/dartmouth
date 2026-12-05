"""The 7-step investigation loop. The model proposes, code verifies (agent.md).
Yields SSE-ready dicts: {"event": "step"|"text"|"finding"|"done", "data": {...}}."""
import re

from .. import query as q
from . import llm, prompts, tools as T

N_DROPPED, N_CONTRAST, MAX_ROUNDS = 12, 6, 2
IGNORE_TYPES = {"page_view", "scroll", "click"}


def _step(label, tool="investigate", **kw):
    return {"event": "step", "data": {"tool": tool, "label": label, **kw}}


def _text(t):
    return {"event": "text", "data": {"delta": t}}


def _done(**kw):
    return {"event": "done", "data": kw}




# ---------------------------------------------------------------- step 1: pick ad / step / device
def pick_target(site, base, ad_id):
    """Only ads with loss_status=ok (compute_losses) are candidates; highest lost money first."""
    rows, _ = T.ad_table(base)
    ok = [r for r in rows if r["loss_status"] == "ok"]
    if ad_id:
        row = next((r for r in rows if r["ad_id"] == ad_id), None)
        if not row:
            return None, "Bu reklam için bu dönemde veri bulamadım. " + T.NO_DATA
        if row["loss_status"] != "ok":
            why = T.STATUS_TEXT.get(row["loss_status"], "kaybedilen para hesaplanamıyor")
            return None, f"“{row['name']}” için {why}. {T.NO_DATA}"
    else:
        if not ok:
            return None, T.NO_DATA
        row = next((r for r in ok if (r["lost_money"] or 0) > 0), None)
        if not row:
            return None, "Ortalamanın altında kalıp para kaybettiren bir reklam görünmüyor."
    if not row["worst_step"]:
        return None, f"“{row['name']}” hiçbir adımda site ortalamasının altında değil; belirgin bir sorun bulamadım."
    return row, None


def pick_device(site, base, row, steps):
    """Device with the largest excess drop at the worst step vs. the same device across all ads."""
    key = row["worst_step"]["key"]
    ad_fn = q.funnel(base.with_(ad_id=row["ad_id"]), "device")
    all_fn = {b["key"]: b for b in q.funnel(base, "device")["breakdown"]}
    idx = next(i for i, s in enumerate(steps) if s["key"] == key)
    best = None
    for b in ad_fn["breakdown"]:
        st, prev = b["steps"][idx], b["steps"][idx - 1]
        ref = all_fn.get(b["key"])
        if prev["count"] < q.cohort.MIN_N or not ref:
            continue
        gap = ref["steps"][idx]["rate_prev"] - st["rate_prev"]
        score = gap * prev["count"]
        if gap > 0 and (best is None or score > best[0]):
            best = (score, b["key"])
    return best[1] if best else None


# ---------------------------------------------------------------- steps 2-3: sample + read
def sample_and_read(site, base, row, device, prev_key, key, df, dt):
    dropped = T.list_sessions(site, row["ad_id"], reached=prev_key, not_reached=key, device=device, limit=N_DROPPED,
                              date_from=df, date_to=dt, prefer_recording=True)["sessions"]
    cf = base.with_(exclude_ad_id=row["ad_id"], device=device)
    res = q.sessions(cf, reached=f"{prev_key},{key}" if prev_key != key else key, limit=N_CONTRAST * 4)["rows"]
    contrast = sorted(res, key=lambda r: not r["has_recording"])[:N_CONTRAST]
    read = lambda ss: [T.get_session_timeline(site, s["id"]) for s in ss]  # noqa: E731
    return read(dropped), read(contrast)


# ---------------------------------------------------------------- step 4: hypotheses
def heuristic_candidates(dropped, contrast, step_event, skip_events):
    """Rank event types / flags / page prefixes by lift = share_in_dropped / share_in_contrast (contrast floor 0.1).
    Frequent-but-not-lifted features stay in the list (lower rank): verification, not lift, decides."""
    def feats(s):
        f = {("after_event", t) for t in s["_types"] if t not in IGNORE_TYPES and t not in skip_events
             and t not in ("rage_click", "js_error")}
        if s["signals"]["rage_click"]:
            f.add(("has_rage_click", True))
        if s["signals"]["js_error"]:
            f.add(("has_error", True))
        for p in s["_pages"]:
            m = re.match(r"(/[^/]+/[^/]+|/[^/]+)", p)
            if m:
                f.add(("page_prefix", m.group(1)))
        return f
    fd, fc = [feats(s) for s in dropped], [feats(s) for s in contrast]
    out = []
    for feat in set().union(*fd) if fd else []:
        sd = sum(feat in f for f in fd) / len(fd)
        sc = sum(feat in f for f in fc) / len(fc) if fc else 0.0
        lift = sd / max(sc, 0.1)
        trivial = feat[0] == "page_prefix" and sd > 0.9  # every dropped session landed there: not discriminating
        if sd >= 0.2 and not trivial:
            out.append((lift, sd, feat))
    out.sort(key=lambda x: (-x[0], -x[1], str(x[2])))
    return out


def quick_exit_candidates(base, row):
    """Quick-exit family: the ad's most common landing page, outcome = exit within 15 s."""
    from collections import Counter
    rows = q.sessions(base.with_(ad_id=row["ad_id"]), limit=60)["rows"]
    cnt = Counter(m.group(1) for r in rows if r["landing_path"] and (m := re.match(r"(/[^/]+/[^/]+|/[^/]+)", r["landing_path"])))
    return [{"page_prefix": p} for p, _ in cnt.most_common(1)]


def outcome_for(step, step_event):
    return {"not_event": step_event} if step_event else {"exit_within_s": 15}


def build_rule(row, device, condition, outcome):
    cohort = {"ad_id": row["ad_id"], **({"device": device} if device else {})}
    return {"cohort": cohort, "condition": condition, "outcome": outcome}


# ---------------------------------------------------------------- step 6: write
def describe(rule):
    c, o = rule["condition"], rule["outcome"]
    return f"condition={c} outcome={o}"


def write_text(v, f, mode, ad_name, device):
    """LLM title/detail/action given only verified numbers; falls back to the template per field."""
    tpl = T.template_text(v["rule"], f)
    if mode != "llm":
        return tpl, "template"
    facts = {"grup_orani_pct": T.pct(v["rate_ad"]), "diger_reklamlar_orani_pct": T.pct(v["rate_cmp"]),
             "grup_oturum_sayisi": v["n_ad"], "karsilastirma_oturum_sayisi": v["n_cmp"], "p_degeri": f["p_value_str"],
             "kosul_orani_pct": None if f["cond_share"] is None else T.pct(f["cond_share"]),
             "gunluk_kayip": round(v.get("lost_per_day") or 0), "para_birimi": v.get("currency")}
    notes = [e["note"] for e in v.get("evidence", [])]
    try:
        out = llm.chat_json([{"role": "system", "content": prompts.WRITER_SYSTEM},
                             {"role": "user", "content": prompts.writer_user(ad_name, device, describe(v["rule"]), facts, notes)}],
                            prompts.WRITER_SCHEMA, "finding_text")
    except llm.LLMUnavailable:
        return tpl, "template"
    text, used = {}, 0
    for k in ("title", "detail", "action"):
        val = out.get(k)
        if isinstance(val, str) and val.strip() and T.numbers_ok(val, f["allowed"]):
            text[k], used = val.strip(), used + 1
        else:
            text[k] = tpl[k]
    return text, ("llm" if used == 3 else "llm+template" if used else "template")


# ---------------------------------------------------------------- the loop
def investigate(site, ad_id=None, date_from=None, date_to=None):
    mode = "llm" if llm.available() else "heuristic"
    yield _step("Çalışma modu: " + ("model destekli (" + llm.model_name() + ")" if mode == "llm"
                                     else "Basit mod (model kapalı)"), "mode", mode=mode)
    try:
        yield from _run(site, ad_id, date_from, date_to, mode)
    except Exception as e:  # noqa: BLE001 - the demo must never crash mid-stream
        yield _text(f"İnceleme sırasında beklenmeyen bir hata oluştu ({type(e).__name__}). Lütfen tekrar dene.")
        yield _done(error=str(e)[:200], mode=mode)


def _run(site, ad_id, df, dt, mode):
    base = T.base_filters(site, df, dt)
    steps = q.get_steps(site)

    # 1. pick ad, step, device
    yield _step("Reklam metrikleri okunuyor", "get_ad_metrics")
    row, msg = pick_target(site, base, ad_id)
    if msg:
        yield _text(msg)
        yield _done(mode=mode)
        return
    key = row["worst_step"]["key"]
    idx = next(i for i, s in enumerate(steps) if s["key"] == key)
    prev_key = steps[max(idx - 1, 0)]["key"]
    step = steps[idx]
    step_event = step["match"] if step["kind"] == "event" and step.get("match") else None
    yield _step("Huni cihaz kırılımı okunuyor", "get_funnel")
    device = pick_device(site, base, row, steps)
    yield _step(f"Hedef: {row['name']} — en zayıf adım “{row['worst_step']['name']}”"
                + (f", cihaz: {T.DEVICE_ADV.get(device, device)}" if device else ""), "pick", ad_id=row["ad_id"],
                step_key=key, device=device)

    # 2-3. sample + read
    dropped, contrast = sample_and_read(site, base, row, device, prev_key, key, df, dt)
    if not dropped:
        yield _text(f"“{row['name']}” için {step['name']} adımında düşen oturum örneği bulamadım; yorum yapmayacağım.")
        yield _done(mode=mode)
        return
    yield _step(f"{len(dropped)} düşen + {len(contrast)} karşılaştırma oturumu izleniyor", "get_session_timeline",
                sessions=[s["session_id"] for s in dropped])

    types = T.event_types(site, df, dt)
    past = [f for f in q.findings(site, ad_id=row["ad_id"]) if f["status"] in ("approved", "rejected")]
    rejected = {T.rule_key(f["rule"]) for f in past if f["status"] == "rejected"}
    skip_events = {s["match"] for s in steps if s["kind"] == "event" and s.get("match")}

    # 4-5. hypothesise + verify, <= 2 rounds
    tried, failures, passed = set(), [], []
    heur = heuristic_candidates(dropped, contrast, step_event, skip_events)
    for rnd in range(MAX_ROUNDS):
        cands = []  # (reason, rule)
        if mode == "llm":
            try:
                out = llm.chat_json([
                    {"role": "system", "content": prompts.HYPOTHESIS_SYSTEM},
                    {"role": "user", "content": prompts.hypothesis_user(
                        row, row["worst_step"], device, sorted(types - IGNORE_TYPES), dropped, contrast, past, failures)}],
                    prompts.HYPOTHESIS_SCHEMA, "hypotheses")
                for h in (out.get("hypotheses") or [])[:3]:
                    r = h.get("rule") or {}
                    clean = lambda d: {k: v for k, v in (d or {}).items() if v not in (None, False, "")}  # noqa: E731
                    cands.append((h.get("reason_tr", ""), build_rule(row, device, clean(r.get("condition")),
                                                                     clean(r.get("outcome")) or outcome_for(step, step_event))))
            except llm.LLMUnavailable:
                mode = "heuristic"
                yield _step("Model yanıt vermedi; Basit moda geçildi", "mode", mode=mode)
        if mode != "llm":
            for lift, share, (ck, cv) in heur[rnd * 3: rnd * 3 + 3]:
                cands.append((f"{ck}={cv}", build_rule(row, device, {ck: cv}, outcome_for(step, step_event))))
            if rnd == 1:  # second round: also try "leaves within seconds of landing"
                for cond in quick_exit_candidates(base, row):
                    cands.insert(0, ("hızlı çıkış", build_rule(row, device, cond, {"exit_within_s": 15})))
        valid = []
        for reason, rule in cands:
            try:
                rule = T.validate_rule(rule, types)
            except (ValueError, TypeError):
                continue  # invalid / invented event types are dropped by code
            k = T.rule_key(rule)
            if k in tried or k in rejected:
                continue
            tried.add(k)
            valid.append((reason, rule))
        if not valid:
            continue
        for reason, rule in valid:
            yield _step("Hipotez sınanıyor: " + (reason if mode == "llm" and reason else _label(rule)), "compare_cohorts")
            v = T.verify_rule(site, rule, df, dt, step_fallback=key)
            why = ("geçti" if v["passed"] else "yetersiz örnek (n<30), geçmedi" if min(v["n_ad"], v["n_cmp"]) < q.cohort.MIN_N
                   else "geçmedi")
            yield _step(f"Sonuç: %{T.pct(v['rate_ad'])} ve %{T.pct(v['rate_cmp'])} (n={v['n_ad']} ve {v['n_cmp']}), "
                        f"p={T.fmt_p(v['p_value'])} — {why}", "compare_cohorts", passed=v["passed"])
            if v["passed"]:
                passed.append((reason, v))
            else:
                failures.append({"rule": rule, "rate_ad_pct": T.pct(v["rate_ad"]), "rate_cmp_pct": T.pct(v["rate_cmp"]),
                                 "n_ad": v["n_ad"], "n_cmp": v["n_cmp"], "p": round(v["p_value"], 3)})
        if passed:
            break
        if rnd + 1 < MAX_ROUNDS:
            yield _step("Hiçbir hipotez geçmedi; ikinci tur deneniyor", "investigate")

    if not passed:
        ex = ""
        if failures:
            f0 = failures[0]
            ex = f" Örnek: %{f0['rate_ad_pct']} ve %{f0['rate_cmp_pct']} (n={f0['n_ad']} ve {f0['n_cmp']}, p={T.fmt_p(f0['p'])})."
        yield _text(f"Yeterli kanıt bulamadım: {len(tried)} hipotez sınandı, hiçbiri istatistiksel olarak anlamlı çıkmadı.{ex} "
                    f"Önerim: dönemi genişletip tekrar incelemek.")
        yield _done(mode=mode)
        return

    # 6. choose best (largest share of the ad's lost sessions), then write
    reason, v = max(passed, key=lambda p: p[1].get("lost_share", 0))
    existing = T.find_equivalent(site, v["rule"])
    if existing:
        yield _step("Aynı kuralla bir bulgu zaten kayıtlı; mevcut bulgu gösteriliyor", "draft_action", existing=True)
        yield {"event": "finding", "data": existing}
        yield _text(f"Bu sorun zaten kayıtlı: {existing['title']}. Önerilen adım: {existing['action']}")
        yield _done(mode=mode, finding_id=existing["id"], existing=True)
        return
    f = T.facts_of(v)
    yield _step("Bulgu metni yazılıyor (yalnızca doğrulanmış sayılarla)", "write")
    text, how = write_text(v, f, mode, row["name"], device)

    # 7. persist
    yield _step(f"Bulgu taslağı kaydediliyor — günde yaklaşık {T.money(v['lost_per_day'], row['currency'])}",
                "draft_action")
    finding = T.draft_action(site, row["ad_id"], v["rule"], text["title"], text["detail"], text["action"], df, dt,
                             verified=v)
    if "error" in finding:
        yield _text("Bulgu doğrulanamadı: " + finding["error"])
        yield _done(mode=mode)
        return
    yield {"event": "finding", "data": finding}
    yield _text(f"İnceleme tamamlandı. {finding['title']}. Önerim: {finding['action']}")
    yield _done(mode=mode, finding_id=finding["id"], text_source=how)


def _label(rule):
    c = rule["condition"]
    if c.get("after_event") or c.get("has_event"):
        e = c.get("after_event") or c.get("has_event")
        s = T.EVENT_NOUN.get(e, e)
    elif c.get("has_rage_click"):
        s = "öfke tıklaması"
    elif c.get("has_error"):
        s = "JavaScript hatası"
    else:
        s = c.get("page_prefix", "")
    dev = rule["cohort"].get("device")
    return (T.DEVICE_ADV.get(dev, "") + " + " if dev else "") + s
