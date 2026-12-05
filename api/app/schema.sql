-- PostgreSQL 16. Single source of truth for the data model.
-- All timestamps are timestamptz (UTC). Dates for Meta insights are `date`.
-- Applied by api/app/db.py on startup (idempotent: CREATE ... IF NOT EXISTS).

CREATE TABLE IF NOT EXISTS sites (
  id            text PRIMARY KEY,               -- e.g. 'demo', or short random id
  name          text NOT NULL,
  domain        text NOT NULL,
  is_sample     boolean NOT NULL DEFAULT false, -- true => panel shows "Örnek veri" band
  meta_account_id text,                         -- act_XXXX, null until connected
  meta_token    text,                           -- long-lived token (hackathon: plain; prod: encrypt)
  first_event_at timestamptz,                   -- set on first /collect hit (setup screen polls this)
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- Meta ads (from Marketing API /ads?fields=creative{...}, or seed)
CREATE TABLE IF NOT EXISTS ads (
  id              text PRIMARY KEY,            -- Meta ad_id (join key, never the name)
  site_id         text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  campaign_id     text, campaign_name text,
  adset_id        text, adset_name    text,
  name            text NOT NULL,
  status          text NOT NULL DEFAULT 'ACTIVE', -- ACTIVE | PAUSED
  creative_title  text, creative_body text, image_url text,
  destination_url text,                         -- link from creative; used by "Reklam bağlantısı kontrolü"
  url_tags        text                          -- Ads Manager "URL parameters"; missing ad_id => flagged
);
CREATE INDEX IF NOT EXISTS ads_site ON ads(site_id);

-- Daily Meta insights, level=ad, time_increment=1
CREATE TABLE IF NOT EXISTS ad_insights (
  ad_id        text NOT NULL REFERENCES ads(id) ON DELETE CASCADE,
  date         date NOT NULL,
  spend        numeric(12,2) NOT NULL DEFAULT 0,  -- in site currency (USD for demo)
  impressions  integer NOT NULL DEFAULT 0,
  link_clicks  integer NOT NULL DEFAULT 0,
  purchases    integer NOT NULL DEFAULT 0,        -- Meta-reported (actions: purchase), for contrast only
  device_split jsonb,                             -- optional breakdown {"mobile":0.8,"desktop":0.2} (estimates)
  PRIMARY KEY (ad_id, date)
);

CREATE TABLE IF NOT EXISTS visitors (
  id            text PRIMARY KEY,                -- uuid from tracker (localStorage)
  site_id       text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  first_seen    timestamptz NOT NULL,
  first_ad_id   text,                            -- first-touch ad
  first_source  text
);

CREATE TABLE IF NOT EXISTS sessions (
  id            text PRIMARY KEY,                -- uuid from tracker; new after 30 min inactivity
  site_id       text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  visitor_id    text NOT NULL,
  started_at    timestamptz NOT NULL,
  ended_at      timestamptz NOT NULL,            -- updated on every event
  landing_url   text, landing_path text, referrer text,
  ad_id         text,                            -- last-touch ad (this session); NULL if not from an ad
  adset_id      text, campaign_id text,
  utm_source    text, utm_medium text, utm_campaign text, fbclid text,
  source        text NOT NULL DEFAULT 'direct',  -- meta | google | organic_social | referral | direct | email
  device        text NOT NULL,                   -- mobile | tablet | desktop
  browser       text, os text,
  screen_w      integer,
  in_app_browser boolean NOT NULL DEFAULT false, -- FBAN/FBAV/Instagram UA
  page_count    integer NOT NULL DEFAULT 0,
  event_count   integer NOT NULL DEFAULT 0,
  has_rage_click boolean NOT NULL DEFAULT false,
  has_error     boolean NOT NULL DEFAULT false,
  has_recording boolean NOT NULL DEFAULT false,
  is_synthetic  boolean NOT NULL DEFAULT false   -- seed / scripted test traffic (said openly to jury)
);
CREATE INDEX IF NOT EXISTS sessions_site_time ON sessions(site_id, started_at);
CREATE INDEX IF NOT EXISTS sessions_ad ON sessions(ad_id);

-- Event types emitted by tracker (fixed): page_view, click, scroll, form_start, form_submit,
-- form_abandon, rage_click, js_error; plus custom events via track(name, props):
-- e-commerce: view_item, size_chart_open, add_to_cart, begin_checkout, add_payment_info, purchase
CREATE TABLE IF NOT EXISTS events (
  id          bigserial PRIMARY KEY,
  site_id     text NOT NULL,
  session_id  text NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  visitor_id  text NOT NULL,
  ts          timestamptz NOT NULL,
  type        text NOT NULL,                     -- one of the above, or any custom name
  path        text,                              -- cleaned URL path (no query except utm/ad params dropped)
  title       text,
  -- denormalised for fast filtering
  ad_id       text, device text,
  -- click
  selector    text, text text, x integer, y integer, page_w integer, page_h integer,
  -- scroll
  scroll_pct  integer,
  -- free-form (form id, error message/file/line, custom props, value/currency for purchase)
  props       jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS events_site_time ON events(site_id, ts);
CREATE INDEX IF NOT EXISTS events_session ON events(session_id, ts);
CREATE INDEX IF NOT EXISTS events_type ON events(site_id, type);

-- rrweb chunks; files live at $DATA_DIR/recordings/{session_id}/{seq:05d}.json.gz
CREATE TABLE IF NOT EXISTS recording_chunks (
  session_id  text NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  seq         integer NOT NULL,
  first_ts    timestamptz NOT NULL,
  path        text NOT NULL,
  PRIMARY KEY (session_id, seq)
);

-- Goals are defined in the panel; tracker sends nothing extra.
CREATE TABLE IF NOT EXISTS goals (
  id          serial PRIMARY KEY,
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  name        text NOT NULL,                     -- "Satın alma"
  kind        text NOT NULL,                     -- event | page | custom
  match       text NOT NULL,                     -- event type, path prefix, or custom event name
  is_primary  boolean NOT NULL DEFAULT false,
  sort        integer NOT NULL DEFAULT 0
);

-- Fixed funnel per site (ordered). Default: landing → product → cart → checkout → purchase
CREATE TABLE IF NOT EXISTS funnel_steps (
  site_id  text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  idx      integer NOT NULL,
  key      text NOT NULL,                        -- landing | product | cart | checkout | purchase
  name     text NOT NULL,                        -- "İniş", "Ürün", "Sepet", "Ödeme", "Satın alma"
  kind     text NOT NULL,                        -- session (always true) | event | page
  match    text,
  PRIMARY KEY (site_id, idx)
);

CREATE TABLE IF NOT EXISTS page_snapshots (
  site_id    text NOT NULL,
  path       text NOT NULL,
  device     text NOT NULL,                      -- mobile (390) | desktop (1440)
  image_path text NOT NULL,                      -- $DATA_DIR/snapshots/...
  width      integer NOT NULL, height integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, path, device)
);

CREATE TABLE IF NOT EXISTS saved_reports (
  id         serial PRIMARY KEY,
  site_id    text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  name       text NOT NULL,
  spec       jsonb NOT NULL,                     -- same body as POST /api/query
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Agent output. A finding exists only if its hypothesis passed the cohort test.
CREATE TABLE IF NOT EXISTS findings (
  id            serial PRIMARY KEY,
  site_id       text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  ad_id         text REFERENCES ads(id) ON DELETE SET NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  title         text NOT NULL,                   -- one sentence, plain Turkish
  detail        text NOT NULL,                   -- 2–4 sentences
  step_key      text,                            -- funnel step where the drop happens
  device        text,                            -- if device-specific
  rule          jsonb NOT NULL,                  -- measurable rule (see metrics.md §Rules)
  rate_ad       double precision NOT NULL, n_ad integer NOT NULL,
  rate_cmp      double precision NOT NULL, n_cmp integer NOT NULL,
  p_value       double precision NOT NULL,
  lost_per_day  numeric(12,2) NOT NULL,
  evidence      jsonb NOT NULL,                  -- [{session_id, t_ms, note}]
  action        text NOT NULL,                   -- single recommended action
  status        text NOT NULL DEFAULT 'pending', -- pending | approved | rejected
  origin        text NOT NULL DEFAULT 'agent'    -- agent | seed
);

CREATE TABLE IF NOT EXISTS agent_threads (
  id         text PRIMARY KEY,
  site_id    text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  title      text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agent_messages (
  id         bigserial PRIMARY KEY,
  thread_id  text NOT NULL REFERENCES agent_threads(id) ON DELETE CASCADE,
  role       text NOT NULL,                      -- user | assistant | tool
  content    jsonb NOT NULL,                     -- {text} | {finding_id} | {tool, args, result}
  created_at timestamptz NOT NULL DEFAULT now()
);
