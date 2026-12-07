# preorder-service

The backend that decides what is a preorder at Kitchen Arts & Letters, tracks
how many copies customers have committed to, and runs the operational jobs that
follow from that: shipping-profile grouping, order tagging, NYT reporting, and
international cart isolation. The admin-dashboard renders its data read-only.

**Before trusting any doc here, read [`docs/DOCS_STATUS.md`](docs/DOCS_STATUS.md)**,
the registry of what is current, what is known to be wrong, and the live code
landmines. Orientation and working conventions are in
[`docs/BACKEND_HANDOFF.md`](docs/BACKEND_HANDOFF.md). Cross-project tracking
lives in GitHub Issues at `kitchenartsandletters/kal-ops` (label
`proj:preorder-service`, prefix `PRE`).

> The previous README, a phase-by-phase development journal, is archived at
> [`docs/archive/README_development_history.md`](docs/archive/README_development_history.md).
> It is history, not a reference.

## Branches and deploys

`main` is live. Railway auto-deploys on merge to `main` (the branch Railway
builds is set in the Railway dashboard). Open every PR against `main` from a
short-lived branch. See [`CLAUDE.md`](CLAUDE.md).

## What it does

| Area | Where | Notes |
|---|---|---|
| **Classification** | `classification/engine.py`, `orchestrator.py` | Assigns each product one status: `active_preorder`, `early_stock_arrival`, `historical_preorder`, `anomaly_*`, or `not_a_preorder_product`. Written to `preorder.product_status`; everything else reads it. Pub-date changes are logged to `preorder.pubdate_history`. |
| **Commitment ledger** | `build_commitment_ledger.py`, `persistence.py` | Derives `preorder.commitment_ledger` from the raw `preorder.tracking` events. Per-topic unique indexes make double counting impossible; repairs write `tracking`, never the ledger. |
| **Lifecycle snapshots** | `lifecycle_snapshotter.py` | Freezes each title's presale cohort once it crosses its pub date (`preorder.lifecycle_snapshot`). |
| **Holds** | `services/hold_service.py`, `routes/admin_holds.py` | Explicit `preorder.preorder_hold` rows keep a past-dated title active; expiry is evaluated in ET. |
| **Shipping profiles** | `services/shipping_profiles.py`, `release_week.py`, `week_profiles.py`, `week_migration.py`, `week_reconcile.py` | Groups preorders onto one Shopify delivery profile per Sun–Sat release week. See [`docs/shipping_profiles.md`](docs/shipping_profiles.md). |
| **Order tagging** | `jobs/order_tagger.py`, `routes/admin_tagger.py` | Tags Shopify orders that contain preorder titles. |
| **NYT reporting** | `jobs/nyt_notifier.py`, `jobs/nyt_reporter.py`, `routes/admin_nyt.py` | Builds and uploads the weekly NYT report. Read [`docs/nyt_reporting_week_model.md`](docs/nyt_reporting_week_model.md) before touching anything week-related. |
| **intl-solo** | `services/intl_solo_*.py`, `jobs/intl_solo_sweep.py`, `routes/admin_intl_solo.py` | Keeps international carts to one unshipped title. See [`docs/intl_solo.md`](docs/intl_solo.md). |
| **Cleanup** | `services/shopify_cleanup.py`, `services/cleanup_guard.py`, `routes/admin_cleanup.py` | Post-release product cleanup (description, collection, unpublish). |

Supabase schema `preorder` holds the read models and state; the views the
dashboard reads (`vw_preorder_products`, `vw_run_state`,
`vw_preorder_release_queue`, the alert views) are defined by the files in
`db/migrations/`. Three of them are consumed by other services; the contracts
are in DOCS_STATUS (C1–C3) and BACKEND_HANDOFF ("The estate").

## HTTP API

`main.py` mounts the routers below. Interactive docs are at `/docs` on a running
instance.

| Prefix | Router | Auth |
|---|---|---|
| `/admin/preorders/...` | `admin_preorders`, `admin_holds`, `admin_pubdate`, `admin_shipping`, `admin_tagger`, `admin_nyt`, `admin_intl_solo`, `admin_cleanup` | `X-Admin-Token` header = `PREORDER_ADMIN_TOKEN` |
| `/reclassify/...` | `reclassify` | `X-Admin-Key` header = `RECLASSIFY_ADMIN_KEY` |
| `/internal/event` | `internal_events` | `X-Admin-Key` header = `PREORDER_ADMIN_TOKEN` |
| `/webhooks/...` | `webhooks` | HMAC: Shopify signature or the webhook-gateway signature (`GATEWAY_HMAC_SECRET`) |
| `/healthz` | — | none |

`routes/approvals.py` exists but is deliberately **not mounted** (Landmine 9);
a test fails if it is mounted again without auth. The two auth outliers are
recorded in DOCS_STATUS Landmine 10.

## Jobs

Scheduled work runs as separate Railway cron services, each calling one job
through a single entry point. Schedules live in Railway, not in this repo.

```bash
python jobs/run.py --job <name> [--dry-run] [--limit N] [--topic T] [--since ISO]
```

Jobs: `commitment_ledger`, `lifecycle_snapshotter`, `ledger_reconciliation`,
`pub_date_transition`, `order_tagger`, `nyt_notifier`, `nyt_reporter`,
`intl_solo_sweep`. Note that `ledger_reconciliation` has not run since
2026-03-31 and must not be revived as-is (Landmine 21).

`.github/workflows/weekly_release_engine.yml` and both `weekly_release_engine.py`
files belong to a retired phase and are slated for removal (Landmine 1).

## Operator scripts

`scripts/` holds one-off and repair tools. They dry-run by default and write
only with `--apply`. The ones in current use are named in BACKEND_HANDOFF
("Open work"), for example `verify_open_commitment_lines.py` (read-only) and
`repair_missing_fulfillments.py`. `scripts/smoke_shopify_api_version.py` is the
read-only check to run before any Shopify API version bump.

## Configuration

Environment variable **names** only; values live in Railway. Shopify auth is the
OAuth client-credentials grant (`shopify_token.py`); `SHOPIFY_ACCESS_TOKEN` is
retired and read by nothing.

| Variable | Used for |
|---|---|
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Supabase (service role) |
| `DATABASE_URL` | Direct Postgres (`db/connection.py`, `ledger_reconciliation.py`) |
| `SHOP_URL` | The `.myshopify.com` host, not the custom domain |
| `SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET` | Shopify client-credentials grant |
| `SHOPIFY_API_VERSION` | Overrides the code default in `shopify_version.get_api_version()` (legacy fallback: `API_VERSION`). Never hard-code a version; a test enforces this. |
| `PREORDER_ADMIN_TOKEN` | Admin and internal route auth |
| `RECLASSIFY_ADMIN_KEY` | `/reclassify` auth |
| `SHOPIFY_API_KEY`, `GATEWAY_HMAC_SECRET` | Webhook signature checks |
| `SHIPPING_REFERENCE_PROFILE_GID` | Delivery profile whose carrier setup new week profiles clone. Should be the app-owned carrier template (`scripts/create_carrier_template.py`); see `docs/market_driven_shipping.md` |
| `SHIPPING_LOCATION_GID` | Optional. Shipping origin for new profiles; defaults to the Kitchen Arts & Letters location. Set on the dev store |
| `NYT_PORTAL_URL`, `NYT_PORTAL_USERNAME`, `NYT_PORTAL_PASSWORD` | NYT upload (Playwright; the Docker image installs Chromium for it) |
| `MAILTRAP_API_TOKEN`, `EMAIL_SENDER`, `EMAIL_RECIPIENTS`, `ADMIN_DASHBOARD_URL` | NYT notification email |
| `INTL_SOLO_AUTO_TAG` | intl-solo automation switch |

Several routers and jobs read env at import time, so `import main` needs a full
environment (Landmine 10). The test suite supplies placeholders.

## Local development

Python 3.13. Use a virtual environment.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt     # includes requirements.txt
python -m pytest                        # offline; 435 tests pass as of 2026-12-07
uvicorn main:app --reload               # needs a real .env to talk to Supabase/Shopify
```

Tests run fully offline: `tests/conftest.py` supplies placeholder env and
`tests/fakes.py` provides `FakeSupabase`, which mirrors the production
`.schema(...).table(...)` chains. Use it instead of `MagicMock`.

Production runs from the `Dockerfile` (`uvicorn main:app` on port 8080).

## Repository layout

| Path | Contents |
|---|---|
| `classification/` | The classifier (`engine.py`), its input/result types, date helpers |
| `routes/` | FastAPI routers |
| `services/` | Domain services (holds, shipping profiles, intl-solo, cleanup, reclassification) |
| `jobs/` | Cron jobs and `run.py` |
| `scripts/` | Operator and repair scripts (dry run by default) |
| `db/migrations/` | SQL applied to production; files are the record (see BACKEND_HANDOFF, "Migrations") |
| `audits/` | Alignment audit and bulk reclassify |
| `tests/` | pytest suite |
| `preorder-bulk-importer/` | Separate tool: Edelweiss enrichment to Shopify import CSV (own README) |
| `docs/` | Technical docs; start with `DOCS_STATUS.md` |

## Docs index

| Doc | Status (see DOCS_STATUS for detail) |
|---|---|
| [`docs/DOCS_STATUS.md`](docs/DOCS_STATUS.md) | Authoritative registry |
| [`docs/BACKEND_HANDOFF.md`](docs/BACKEND_HANDOFF.md) | Current orientation |
| [`docs/shipping_profiles.md`](docs/shipping_profiles.md) | Current |
| [`docs/nyt_reporting_week_model.md`](docs/nyt_reporting_week_model.md) | Current |
| [`docs/intl_solo.md`](docs/intl_solo.md) | Current |
| [`docs/phase_unified_pubdate_rev2.md`](docs/phase_unified_pubdate_rev2.md) | Current plan; several moves have shipped (see DOCS_STATUS) |
| [`docs/branches-and-deploys.md`](docs/branches-and-deploys.md) | Current |
| `docs/Preorder Classification Specification.md`, `docs/Trust_Tier_Labeling.md`, `docs/test_matrix.md` | Not yet re-verified; prefer the code |
| `docs/phase_unified_pubdate_and_tag_simplification.md` | Superseded |
| `docs/archive/` | Historical only |
