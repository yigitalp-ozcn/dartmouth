-- PostgreSQL 16. Single source of truth for the data model.
-- All timestamps are timestamptz (UTC).
-- Applied by api/app/db.py on startup (idempotent: CREATE ... IF NOT EXISTS).

CREATE TABLE IF NOT EXISTS sites (
  id            text PRIMARY KEY,               -- e.g. 'demo', or short random id
  name          text NOT NULL,
  domain        text NOT NULL,
  is_sample     boolean NOT NULL DEFAULT false, -- true => panel shows "Örnek veri" band
  first_event_at timestamptz,                   -- set on first /collect hit (setup screen polls this)
  created_at    timestamptz NOT NULL DEFAULT now(),
  extra_domains text[] NOT NULL DEFAULT '{}',    -- allowed hosts besides domain (api.md, "Site boundary")
  timezone      text NOT NULL DEFAULT 'Europe/Istanbul', -- IANA; days are cut in this zone
  rejected_count integer NOT NULL DEFAULT 0,     -- /collect + /record requests from a host that is not allowed
  rejected_last_at timestamptz,
  meta_skipped  boolean NOT NULL DEFAULT false,  -- setup step 3 skipped
  url_params_copied_at timestamptz               -- setup step 4 done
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
  is_synthetic  boolean NOT NULL DEFAULT false,  -- seed / scripted test traffic (said openly to jury); countable
  is_bot        boolean NOT NULL DEFAULT false,  -- crawler / tool user agent; never counted
  is_test       boolean NOT NULL DEFAULT false,  -- ?pc_test=1 or X-Postclick-Test; never counted
  has_full_snapshot boolean NOT NULL DEFAULT false -- a recording chunk holds an rrweb type 2 event (playable)
);
CREATE INDEX IF NOT EXISTS sessions_site_time ON sessions(site_id, started_at);
CREATE INDEX IF NOT EXISTS sessions_site_ended ON sessions(site_id, ended_at);  -- live visitors, retention, closing
CREATE INDEX IF NOT EXISTS sessions_ad ON sessions(ad_id);
-- Frustration score (metrics.md, "Frustration score"): computed when the session closes (30 min without events)
-- and again by the nightly job. NULL = not scored yet (open session). signals: {"rage_click": {"count": 2, "points": 30}}
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS frustration_score smallint;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS frustration_signals jsonb;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS frustration_at timestamptz;
CREATE INDEX IF NOT EXISTS sessions_unscored ON sessions(ended_at) WHERE frustration_at IS NULL;

-- Event types emitted by tracker (fixed): page_view, click, scroll, form_start, form_submit,
-- form_abandon, rage_click, js_error, dead_click, api_error, slow_load; plus custom events via track(name, props):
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
  sort        integer NOT NULL DEFAULT 0,
  meta_action_type text                          -- Meta action_type for the measurement audit; NULL = no mapping
);

-- Existing databases: add meta_action_type once and fill the defaults only at that moment,
-- so a mapping the user clears later is never re-filled (contracts/metrics.md, "Measurement audit").
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_name = 'goals' AND column_name = 'meta_action_type') THEN
    ALTER TABLE goals ADD COLUMN meta_action_type text;
    UPDATE goals SET meta_action_type = CASE match
        WHEN 'purchase' THEN 'offsite_conversion.fb_pixel_purchase'
        WHEN 'add_to_cart' THEN 'offsite_conversion.fb_pixel_add_to_cart'
        WHEN 'form_submit' THEN 'lead'
        WHEN 'lead' THEN 'lead'
        WHEN 'complete_registration' THEN 'offsite_conversion.fb_pixel_complete_registration'
      END
    WHERE kind <> 'page';
  END IF;
END $$;

-- Fixed funnel per site (ordered). Default: landing → product → cart → checkout → purchase
CREATE TABLE IF NOT EXISTS funnel_steps (
  site_id  text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  idx      integer NOT NULL,
  key      text NOT NULL,                        -- landing | product | cart | checkout | purchase
  name     text NOT NULL,                        -- "Giriş", "Ürün", "Sepet", "Ödeme", "Satın alma"
  kind     text NOT NULL,                        -- session (always true) | event | page
  match    text,
  PRIMARY KEY (site_id, idx)
);
-- one label for the landing page (design.md "Labels"): the old default name becomes "Giriş"; custom names stay
UPDATE funnel_steps SET name = 'Giriş' WHERE key = 'landing' AND name = 'İniş';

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

-- ---------- Meta Ads (read-only, ads_read) ----------
-- Nothing here is ever written back to Meta. Disconnecting clears the token; synced rows stay.

-- OAuth CSRF state: single use, valid for 10 minutes.
CREATE TABLE IF NOT EXISTS meta_oauth_states (
  state       text PRIMARY KEY,
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  return_to   text NOT NULL DEFAULT 'settings',  -- settings | setup
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meta_connections (
  site_id          text PRIMARY KEY REFERENCES sites(id) ON DELETE CASCADE,
  meta_user_id     text,
  token_encrypted  bytea,                          -- Fernet(TOKEN_ENCRYPTION_KEY); NULL after disconnect and for sample
  token_expires_at timestamptz,                    -- NULL = never expires (system user) or unknown
  token_warning    text,                           -- Turkish; e.g. env token could not be made long-lived
  permissions      jsonb NOT NULL DEFAULT '[]'::jsonb, -- /me/permissions "data" as returned
  source           text NOT NULL DEFAULT 'oauth',  -- oauth | env (META_ACCESS_TOKEN) | sample
  connected_at     timestamptz NOT NULL DEFAULT now(),
  disconnected_at  timestamptz,
  last_sync_at     timestamptz,
  last_error       text,                           -- Turkish, shown in the panel
  last_error_at    timestamptz
  -- "sync running" is not stored: it is read from the Postgres advisory lock held during a sync,
  -- so a crash can never leave it stuck.
);

-- Turkish-aware lowercase used for weak campaign-name matching (same mapping as app.meta.text.tr_lower).
-- Explicit mapping: lower() alone depends on the database locale and maps I to i.
CREATE OR REPLACE FUNCTION tr_lower(t text) RETURNS text
  LANGUAGE sql IMMUTABLE PARALLEL SAFE
  AS $$ SELECT lower(translate(btrim(t), 'IİŞĞÜÖÇ', 'ıişğüöç')) $$;

CREATE TABLE IF NOT EXISTS meta_ad_accounts (
  site_id        text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  id             text NOT NULL,                    -- without the act_ prefix
  name           text,
  currency       text,
  timezone_name  text,                             -- e.g. Europe/Istanbul; insights dates use this zone
  account_status integer,
  is_selected    boolean NOT NULL DEFAULT false,
  PRIMARY KEY (site_id, id)
);
CREATE UNIQUE INDEX IF NOT EXISTS meta_ad_accounts_one_selected ON meta_ad_accounts(site_id) WHERE is_selected;

CREATE TABLE IF NOT EXISTS meta_campaigns (
  site_id          text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  id               text NOT NULL,
  account_id       text NOT NULL,
  name             text,
  effective_status text,
  created_time     timestamptz, updated_time timestamptz,
  synced_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, id)
);

CREATE TABLE IF NOT EXISTS meta_adsets (
  site_id          text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  id               text NOT NULL,
  account_id       text NOT NULL,
  campaign_id      text,
  name             text,
  effective_status text,
  created_time     timestamptz, updated_time timestamptz,
  synced_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, id)
);

CREATE TABLE IF NOT EXISTS meta_ads (
  site_id          text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  id               text NOT NULL,
  account_id       text NOT NULL,
  campaign_id      text, adset_id text,
  name             text,
  effective_status text,
  created_time     timestamptz, updated_time timestamptz,
  creative_title   text, creative_body text,
  image_url        text, thumbnail_url text,
  link_url         text,                           -- destination URL from the creative
  url_tags         text,                           -- creative url_tags, e.g. utm_source=facebook&ad_id={{ad.id}}
  synced_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, id)
);

-- One row per ad per day; date is in the ad account's timezone (not UTC).
CREATE TABLE IF NOT EXISTS meta_insights_daily (
  site_id            text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  ad_id              text NOT NULL,
  date               date NOT NULL,
  spend              numeric(14,2) NOT NULL DEFAULT 0,
  impressions        bigint NOT NULL DEFAULT 0,
  clicks             bigint NOT NULL DEFAULT 0,
  inline_link_clicks bigint NOT NULL DEFAULT 0,
  currency           text,
  actions            jsonb NOT NULL DEFAULT '[]'::jsonb, -- Meta "actions" as returned; read by the measurement audit
  action_values      jsonb NOT NULL DEFAULT '[]'::jsonb, -- Meta "action_values" as returned
  synced_at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, ad_id, date)
);

-- ---------- Investigation agent (contracts/agent.md) ----------
-- The prototype's own ad tables are gone: ads and spend now live only in meta_ads / meta_insights_daily.
-- CASCADE only drops the old findings.ad_id foreign key on databases created before; findings rows stay.
DROP TABLE IF EXISTS ad_insights;
DROP TABLE IF EXISTS ads CASCADE;

-- Agent output. A finding exists only if its hypothesis passed the cohort test.
CREATE TABLE IF NOT EXISTS findings (
  id            serial PRIMARY KEY,
  site_id       text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  ad_id         text,                            -- Meta ad id (meta_ads.id); no FK: synced ads may disappear
  created_at    timestamptz NOT NULL DEFAULT now(),
  title         text NOT NULL,                   -- one sentence, plain Turkish
  detail        text NOT NULL,                   -- 2–4 sentences
  step_key      text,                            -- funnel step where the drop happens
  device        text,                            -- if device-specific
  rule          jsonb NOT NULL,                  -- measurable rule (see metrics.md §Rules)
  rate_ad       double precision NOT NULL, n_ad integer NOT NULL,
  rate_cmp      double precision NOT NULL, n_cmp integer NOT NULL,
  p_value       double precision NOT NULL,
  lost_per_day  numeric(12,2) NOT NULL,          -- share of the ad's lost_per_day (compute_losses)
  evidence      jsonb NOT NULL,                  -- [{session_id, t_ms, note}]
  action        text NOT NULL,                   -- single recommended action
  status        text NOT NULL DEFAULT 'pending', -- pending | approved | rejected
  origin        text NOT NULL DEFAULT 'agent'    -- agent | seed
);
CREATE INDEX IF NOT EXISTS findings_site ON findings(site_id, status);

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

-- ---------- Data quality columns on databases created before them (metrics.md, "Countable sessions") ----------
ALTER TABLE sites ADD COLUMN IF NOT EXISTS extra_domains text[] NOT NULL DEFAULT '{}';
ALTER TABLE sites ADD COLUMN IF NOT EXISTS timezone text NOT NULL DEFAULT 'Europe/Istanbul';
ALTER TABLE sites ADD COLUMN IF NOT EXISTS rejected_count integer NOT NULL DEFAULT 0;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS rejected_last_at timestamptz;
-- Rejection reasons (api.md "Ingestion"): header/body host conflict, an id owned by another site, rate limit.
ALTER TABLE sites ADD COLUMN IF NOT EXISTS rejected_host_mismatch integer NOT NULL DEFAULT 0;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS rejected_foreign_id integer NOT NULL DEFAULT 0;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS rate_limited_count integer NOT NULL DEFAULT 0;
-- The tracker's navigator.userAgent from the body, informational only (device and bot come from the header).
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS context_ua text;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS meta_skipped boolean NOT NULL DEFAULT false;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS url_params_copied_at timestamptz;
-- onboarding (api.md, "Onboarding"): the URL the owner entered, what the crawl found, how the tag was installed
ALTER TABLE sites ADD COLUMN IF NOT EXISTS url text;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS profile jsonb;
ALTER TABLE sites ADD COLUMN IF NOT EXISTS install_method text;  -- script | gtm | shopify | wordpress
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS is_bot boolean NOT NULL DEFAULT false;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS is_test boolean NOT NULL DEFAULT false;
-- has_full_snapshot: when added to an existing database, recordings already stored are assumed playable;
-- `python -m app.maintenance.cleanup` rescans the chunk files and corrects it.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_name = 'sessions' AND column_name = 'has_full_snapshot') THEN
    ALTER TABLE sessions ADD COLUMN has_full_snapshot boolean NOT NULL DEFAULT false;
    UPDATE sessions SET has_full_snapshot = has_recording;
  END IF;
END $$;

-- ---------- Privacy (metrics.md, "Consent mode" and "Retention") ----------
ALTER TABLE sites ADD COLUMN IF NOT EXISTS consent_mode text NOT NULL DEFAULT 'persistent';  -- persistent | ask_first | daily
ALTER TABLE sites ADD COLUMN IF NOT EXISTS consent_mode_changed_at timestamptz;             -- last change of consent_mode
ALTER TABLE sites ADD COLUMN IF NOT EXISTS retention_days integer NOT NULL DEFAULT 365;     -- 30 | 90 | 180 | 365 | 730
ALTER TABLE sites ADD COLUMN IF NOT EXISTS recording_retention_days integer NOT NULL DEFAULT 90;  -- 30 | 60 | 90
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS recording_deleted_at timestamptz;             -- recording removed by retention
-- deletions without personal data: what was deleted and how much, never which visitor
CREATE TABLE IF NOT EXISTS privacy_log (
  id                 bigserial PRIMARY KEY,
  site_id            text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  at                 timestamptz NOT NULL DEFAULT now(),
  action             text NOT NULL,                  -- visitor_delete | retention
  sessions_deleted   integer NOT NULL DEFAULT 0,
  events_deleted     integer NOT NULL DEFAULT 0,
  recordings_deleted integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS privacy_log_site ON privacy_log(site_id, at);
CREATE INDEX IF NOT EXISTS sessions_visitor ON sessions(site_id, visitor_id);

-- ---------- Faz 2: session summaries and alerts (metrics.md, "Session summary", "Spike alerts") ----------
CREATE TABLE IF NOT EXISTS session_summaries (
  session_id  text PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  text        text NOT NULL,
  source      text NOT NULL,                 -- model | corrected
  model       text,
  input_hash  text NOT NULL,                 -- md5 of the masked input: a changed timeline makes a new summary
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS alerts (
  id          bigserial PRIMARY KEY,
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  kind        text NOT NULL,                 -- error_spike | frustration_spike | ad_loss_spike | quality_drift | pixel (Faz 4)
  key         text NOT NULL DEFAULT '',      -- error group id, ad id, or ''
  bucket      text NOT NULL,                 -- the window: hour (UTC, ISO) or day: one alert per kind, key and window
  data        jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at  timestamptz NOT NULL DEFAULT now(),
  read_at     timestamptz,
  UNIQUE (site_id, kind, key, bucket)
);
CREATE INDEX IF NOT EXISTS alerts_site_created ON alerts(site_id, created_at DESC);

-- ---------- Accounts, site ownership and leads (api.md, "Accounts", "Site isolation", "Leads") ----------
CREATE TABLE IF NOT EXISTS users (
  id            bigserial PRIMARY KEY,
  email         text NOT NULL UNIQUE,            -- stored lower-cased and trimmed
  name          text NOT NULL DEFAULT '',
  password_hash text NOT NULL,                   -- scrypt$n$r$p$salt_hex$hash_hex
  created_at    timestamptz NOT NULL DEFAULT now()
);
-- NULL = no owner: only the admin (PANEL_PASSWORD session) and open development mode see it;
-- `python -m app.maintenance.users claim` hands it to an account.
ALTER TABLE sites ADD COLUMN IF NOT EXISTS owner_user_id bigint REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS sites_owner ON sites(owner_user_id);
CREATE TABLE IF NOT EXISTS leads (
  id          bigserial PRIMARY KEY,
  name        text NOT NULL,
  email       text NOT NULL,
  company     text NOT NULL DEFAULT '',
  kind        text NOT NULL DEFAULT 'other',     -- ecommerce | agency | other
  budget      text NOT NULL DEFAULT '',
  message     text NOT NULL DEFAULT '',
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- ---------- Faz 3: visitor quality score (metrics.md, "Visitor quality score") ----------
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS quality_score real;                 -- 0-1; null until scored
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS quality_model_version integer;      -- 0 = Basit mod, else quality_models.version
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS quality_reasons jsonb;              -- [{feature, direction, value}] (3)
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS quality_at timestamptz;
CREATE INDEX IF NOT EXISTS sessions_quality_pending ON sessions(started_at) WHERE quality_at IS NULL;
CREATE TABLE IF NOT EXISTS quality_models (
  id            bigserial PRIMARY KEY,
  site_id       text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  version       integer NOT NULL,                -- 1, 2, ... per site
  created_at    timestamptz NOT NULL DEFAULT now(),
  kind          text,                            -- logistic | boosting (the chosen candidate); null when training failed
  train_sessions integer NOT NULL DEFAULT 0, train_goals integer NOT NULL DEFAULT 0,
  test_sessions integer NOT NULL DEFAULT 0, test_goals integer NOT NULL DEFAULT 0,
  data_from     timestamptz, test_from timestamptz, data_to timestamptz,
  metrics       jsonb NOT NULL DEFAULT '{}'::jsonb,  -- chosen: auc, pr_auc, brier, base_rate, calibration[]
  candidates    jsonb NOT NULL DEFAULT '{}'::jsonb,  -- {logistic: {...}, boosting: {...}}
  active_metrics jsonb,                          -- the then-active model on the same test window
  importances   jsonb NOT NULL DEFAULT '[]'::jsonb,  -- [{feature, importance}]
  active        boolean NOT NULL DEFAULT false,
  decision      text NOT NULL,                   -- accepted | rejected
  reason        text NOT NULL DEFAULT '',
  is_sample     boolean NOT NULL DEFAULT false,  -- trained on a sample site's data
  artifact      text,                            -- DATA_DIR/models/<site>/<version>.joblib
  UNIQUE (site_id, version)
);
CREATE UNIQUE INDEX IF NOT EXISTS quality_models_one_active ON quality_models(site_id) WHERE active;

-- ---------- Faz 4: Meta Pixel and Conversions API (metrics.md, "Meta Pixel and Conversions API", "Pixel health") ----------
CREATE TABLE IF NOT EXISTS meta_pixels (
  site_id         text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  id              text NOT NULL,                 -- Pixel (dataset) id
  account_id      text,
  name            text,
  last_fired_time timestamptz,
  is_selected     boolean NOT NULL DEFAULT false,
  fetched_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (site_id, id)
);
CREATE UNIQUE INDEX IF NOT EXISTS meta_pixels_one_selected ON meta_pixels(site_id) WHERE is_selected;
CREATE TABLE IF NOT EXISTS capi_config (
  site_id         text PRIMARY KEY REFERENCES sites(id) ON DELETE CASCADE,
  pixel_id        text,
  token_encrypted bytea,                         -- Fernet; never returned
  test_event_code text,
  enabled         boolean NOT NULL DEFAULT false,
  quality_event   boolean NOT NULL DEFAULT false, -- PostclickQualifiedVisit
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS capi_mappings (
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  source      text NOT NULL,                     -- event type or goal:<id>
  meta_event  text NOT NULL,
  send_capi   boolean NOT NULL DEFAULT true,
  PRIMARY KEY (site_id, source)
);
CREATE TABLE IF NOT EXISTS capi_outbox (
  id              bigserial PRIMARY KEY,
  site_id         text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  source_key      text NOT NULL,                 -- one row per source occurrence (event hash or pcq-<session>)
  session_id      text,
  page_view_id    text,
  source          text NOT NULL,                 -- mapping source, or 'quality'
  event_name      text NOT NULL,
  event_id        text,                          -- resolved by the worker (Pixel twin or pc-<hash>)
  event_time      timestamptz NOT NULL,
  payload         jsonb NOT NULL DEFAULT '{}'::jsonb,
  status          text NOT NULL DEFAULT 'pending', -- pending | sent | failed | preview | skipped
  attempts        integer NOT NULL DEFAULT 0,
  next_attempt_at timestamptz NOT NULL DEFAULT now(),
  last_error      text,
  response        jsonb,
  created_at      timestamptz NOT NULL DEFAULT now(),
  sent_at         timestamptz,
  UNIQUE (site_id, source_key)
);
CREATE INDEX IF NOT EXISTS capi_outbox_due ON capi_outbox(next_attempt_at) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS capi_outbox_site_time ON capi_outbox(site_id, event_time);
CREATE INDEX IF NOT EXISTS events_pixel ON events(session_id) WHERE type = 'pixel_event';
CREATE TABLE IF NOT EXISTS capi_session_ctx (   -- matching data for CAPI, kept 3 days (metrics.md)
  session_id  text PRIMARY KEY,
  site_id     text NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  ip          text, ua text, fbp text, fbc text,
  consent_ok  boolean NOT NULL DEFAULT false,      -- not ask_first, or ask_first after consent
  persistent  boolean NOT NULL DEFAULT false,      -- a persistent visitor id (external_id allowed)
  origin      text,
  updated_at  timestamptz NOT NULL DEFAULT now()
);
