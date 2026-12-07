# Status of documents in `docs/` (and repo-level docs)

Handoffs and reference docs accumulate, and a confident claim inherited from a
stale document costs real time. This file records which documents are current,
which are unaudited, and which contain known errors — plus **live code
landmines** discovered while auditing docs.

**Check this file before trusting anything else in `docs/` or the root
`README.md`.**

A row marked **Not yet re-verified** means exactly that: nobody has checked it
against the live system in this pass. It is not an endorsement. Prefer reading
the code (`shopify_token.py`, `classification/engine.py`, the live Supabase
views) over trusting an unaudited doc.

Last updated: 2026-12-07 (market-driven shipping plan added; docs refresh: README replaced and old one archived; shipping_profiles.md rewritten for the week model; missing rows added)

| Document | Status |
|---|---|
| `docs/DOCS_STATUS.md` (this file) | **Authoritative** for document status only. |
| `docs/shipping_profiles.md` | **Current and authoritative** for shipping profiles. Rewritten 2026-12-07 against `main`: the live **week model** (one profile per Sun–Sat release week, `preorder.shipping_profile_week` mapping, week-plan / week-apply / week-assign / week-aware reconcile), carrier methods cloned from `SHIPPING_REFERENCE_PROFILE_GID`, and the legacy per-date endpoints the dashboard no longer calls. Before this it described only the per-date model and the superseded Path A create. Zone structure, carrier IDs and `includeAllProvinces` are unchanged. |
| `docs/nyt_reporting_week_model.md` | **Current and authoritative** for the NYT reporting two-week model (cycle week vs. sales week), the preorder-inclusion-by-pub-date rule, and the operating rule that the filed `csv_content` — not `release_report_week_start` — is the authority for what was reported. Code citations verified against `main` 2026-09-28. Documents a known defect (`mark-reported` stamps `release_report_week_start` from queue-time `week_anchor`, not the sales week) with the fix for whoever next touches the reporter. Read this before touching anything NYT-reporting week-related. |
| `docs/phase_unified_pubdate_and_tag_simplification.md` | **SUPERSEDED (2026-09-19) by `docs/phase_unified_pubdate_rev2.md`.** Kept for the trail — do NOT build from it. Its premises carry errata **E1–E7** (section below): it proposed a duplicate history table, assumed live date tags, missed the DB override source, rested on a false "override always means earlier" premise, understated the `preorder` tag's coupling, omitted several engine/wiring touch-points, and did not account for Shopify-side and storefront consumers. |
| `docs/phase_unified_pubdate_rev2.md` | **CURRENT — authoritative plan for the unified pub-date / override-collapse / tag-simplification phase. Partly implemented** (Moves 0.1–0.3 and 1c have shipped; Move 1g's code is in but its retirement gates are open; Moves 0.4, 2 and 3 are not started. See the Resolved landmines and BACKEND_HANDOFF "Open work"). §2 (current state) verified 2026-09-19 against `main` `6677400`, the production `preorder` schema, `admin-dashboard` `ac7609a`, and shopify.dev; everything else describes FUTURE state. Contains the locked decisions D1–D10 and blocking gates G1–G4 (G3 enforced in code). Record gate sign-offs in its §5.1 gate log. **Amended 2026-09-21 by A1–A2** (section below): new blocking gate **G5** before any bulk product edit, and the nightly reconciliation sweep becomes required. |
| `docs/Preorder Classification Specification.md` | **Not yet re-verified.** The engine has changed since it was written (added `anomaly_stale_collection`, delayed-import hold, `>=`/`<=` pub-date boundaries, `has_inventory_arrival` gates). Treat `classification/engine.py` as truth; audit this doc against it before relying on it. |
| `docs/Trust_Tier_Labeling.md` | **Not yet re-verified.** Referenced by data-confidence logic; may predate several arrival/reporting changes. |
| `docs/test_matrix.md` | **Not yet re-verified.** |
| root `README.md` | **Current** (rewritten 2026-12-07). Short overview: what the service does, routers and their auth, jobs, env var names, local setup, layout, docs index. Every claim checked against `main` that day; the suite passed (435 tests) in a clean venv. It points here for anything known to be wrong. |
| `docs/archive/README_development_history.md` | **Historical only — do not build from it.** The old 54 KB root README, a phase-by-phase development journal (Phases 1–13, March–June 2026), moved here 2026-12-07 with a banner. Known wrong in places, for example "no Shopify writes" (shipping profiles, cleanup, tagging and intl-solo all write to Shopify) and the weekly release engine workflow (dead, Landmine 1). |
| `docs/BACKEND_HANDOFF.md` | **Current** orientation and working conventions (2026-11-30). Its "Live right now" table is dated; re-check the hold dates before relying on it. |
| `docs/branches-and-deploys.md` | **Current.** Same convention as `CLAUDE.md`. |
| `docs/market_driven_shipping.md` | **Current** (2026-12-07). Done: Option A built (PRE-025), dev-store test passed, attestation submitted. Audit of every delivery-profile operation, ownership classification, scopes, the recommended app-owned-profile path and its caveats, and the phases tracked as kal-ops PRE-007 (#19) sub-issues. Ownership probed 2026-12-07. |
| `docs/mds_devstore_runbook.md` | **Current** (2026-12-07). Owner runbook for the market-driven shipping dev-store test (PRE-026). |
| `docs/intl_solo.md` | **Current and authoritative** for international cart isolation (live since 2026-11-10). |

---

## Where key logic lives (verified — safe to trust)

Facts about *where the truth is computed*, recorded so the next thread doesn't
re-derive or duplicate them.

- **Alert count and list share one source-of-truth view each** (as of PR #21,
  2026-09-19). `preorder.vw_late_arrivals_unresolved` and
  `preorder.vw_no_arrival_unresolved` encode each alert's full definition
  (filters + `alert_dismissals` exclusion) once. `vw_preorder_metrics` counts
  these views; the `/late-arrivals` and `/no-arrival-titles` endpoints select
  them. To change alert logic, edit the view — never re-derive it inline in the
  metric or in the endpoint. (This retired a recurring class of count/list drift
  bugs; do not reintroduce parallel derivations.)
- **The no-arrival alert starts at the tracking cutover, 2026-02-11.**
  `vw_no_arrival_unresolved` filters `effective_pub_date >= '2026-02-11'`
  because no `inventory_arrival` rows exist before then — "no record" would be
  meaningless for older titles. On 2026-10-16 the dashboard's Historical ›
  No Record list showed 5 titles against a pill of 3: the pill (and the
  `/no-arrival-titles` endpoint) read the view, while the list derived its own
  filter client-side and swept in two 2025 titles. The count was right. Same
  rule as PR #21: count and list read ONE view.
- **Preorder holds are explicit, and expiry is evaluated in ET in one place**
  (since 2026-10-16). `preorder.preorder_hold` carries `hold_until` (the LAST
  held day, inclusive), `reason` (`event` | `awaiting_stock`) and a free-text
  `note`. Whether a hold is live is decided by:
  - `services/hold_service.is_active()` in Python, and
  - `vw_preorder_products.hold_active` in SQL, which
    `vw_preorder_release_queue` re-exposes.

  Both apply the same ET rule. Consumers read the boolean; **nothing
  re-derives it from dates** — the classifier's own `date.today()` is the
  container's clock (see Landmine 18), so a date comparison elsewhere would
  disagree for part of each day.
- **A past-dated title is active ONLY while a hold is live.** The engine's old
  inferred "delayed import" rule (past pub date + no arrival => active
  indefinitely) was retired on 2026-10-15 by owner decision. Without a hold,
  such a title reads `anomaly_stale_collection` if it is still in the Preorder
  collection, and `historical_preorder` once removed.
- **Pub-date history already exists** (verified 2026-09-19):
  `preorder.pubdate_history`, written by
  `orchestrator.classify_and_persist_product` whenever the effective pub date
  changes versus `product_status`. Live since 2026-03-03. Extend it — do not
  create a parallel history table (see E1).
- **NYT report membership is defined by the filed CSV, not a column** (see
  `docs/nyt_reporting_week_model.md`). `nyt_report_log.csv_content` is the
  authority for what was reported in a given sales week.
  `release_state.release_report_week_start` can disagree with it (stamped from
  queue-time `week_anchor`), so do not use that column to decide report
  membership or to scope `nyt_uploaded_at` marking. Check ISBN-in-`csv_content`.

---

## Errata — `phase_unified_pubdate_and_tag_simplification.md` (superseded)

The seven premise corrections below were found while verifying the proposal
against live code, the production database, and shopify.dev on 2026-09-19. They
are why the proposal was superseded by `docs/phase_unified_pubdate_rev2.md`,
which is built on the corrected facts. Counts are 2026-09-19 snapshots.

- **E1 — The history table already exists** (§3.2 and Move 1.1 of the original).
  The proposal would create `pub_date_history`. But `preorder.pubdate_history`
  is already live: about 1,880 rows since 2026-03-03, written by the orchestrator
  on every effective-date change. It has a `metadata jsonb` column. Resolution:
  extend the existing table (D2).
- **E2 — Date tags are inert on the live path** (§2.1, §2.3, §2.6). The
  proposal says the classifier reads `MM-DD-YYYY` tags. In reality:
  - `shopify_service` keeps only `YYYY-MM-DD` tags.
  - `ProductMetadata.parsed_date_tags()` keeps only `MM-DD-YYYY` tags.
  - No tag passes both, so `date_tags` is always `[]` in production.
  - There are zero `legacy_tag_fallback` history rows.
  - `anomaly_pubdate_conflict`, `anomaly_multi_date_conflict` and override Case 2
    can never fire.
  - On products: 9,171 valid `MM-DD-YYYY` tags, 9 valid `YYYY-MM-DD` tags, and 2
    malformed tags (`02-29-2022`, `13-02-2020`).
  - Do not "fix" the regex. It would activate `pubdate_conflict` at scale.
- **E3 — Override has two sources** (§1, §2.6). The proposal treats override as
  a metafield only. In reality:
  - `orchestrator` and the alignment audit also read
    `preorder.product_overrides` via `override_service.fetch_override_date`, and
    the DB value **wins**.
  - The table holds one junk row (product `12345`).
  - Its write path, `update_override_date_and_reclassify`, is called by no route
    and writes a column (`updated_by`) the table lacks.
  - `vw_preorder_products.override_status` joins it, and the dashboard sidebar
    renders that column.
  - The metafield is `custom.preorder_override_date`.
- **E4 — "An override always means an earlier date" is false** (§1.1). Of 36
  products with the override metafield:
  - 2 are earlier: the two test titles.
  - 29 are later: 22 historical, 6 active, 1 early stock.
  - 4 have no `pub_date`.
  - 1 is equal.

  The `ui_backdate` migration label built on this premise is retired in favor of
  `override_migration`, with the direction in metadata (D3). Effective dates
  already equal the override value for all 36, so folding is
  effective-date-neutral.
- **E5 — The `preorder` tag gates six predicates, not one** (§2.4). The proposal
  says the tag only gates `historical_preorder`. `_has_preorder_tag` also feeds:
  - `_is_structurally_preorder` (active, early-stock, delayed-import)
  - `anomaly_stale_collection`
  - `anomaly_missing_tag`
  - `anomaly_missing_collection`
  - the `pdp_cleanup` early-stock path

  Every one needs a ruling in Move 3. **Until Move 3 lands, the tag must not be
  removed from released titles** — see cross-service contract C1.
- **E6 — The engine and wiring touch-list is incomplete** (§2.3, §2.5, §2.6).
  - `anomaly_stale_collection` also reads `override_date` and `date_tags`.
  - `classification/types.py` holds a stub `classify_preorder_product`.
  - The orchestrator and the alignment audit do **not** build
    `ClassificationInput` the same way: the audit omits `has_inventory_arrival`.
  - Three different functions are named `reclassify_single_product`.
  - The bulk importer emits a Shopify CSV. It cannot write history rows, and it
    also bakes a release-date sentence into the description HTML.
- **E7 — Shopify-side and storefront consumers were not accounted for** (§2.5,
  §7).
  - The pinned API version `2025-10` stops being accessible on 2026-10-16
    15:00 UTC.
  - Metafield-only edits are not reliably documented to emit `products/update`.
    Shopify's metafield-targeted Events are still `unstable` preview.
  - The storefront theme (`main-product.liquid`) reads the override metafield to
    compute an effective date. It stamps that date on every cart line as
    `properties[_pubdate]`.

  This makes fold-before-delete order load-bearing for a customer-facing
  consumer. See gates G1 and G2 in the revision.

---

## Amendments to `phase_unified_pubdate_rev2.md`

These amendments are recorded here, per this file's convention of not
rewriting large docs inline. They are binding on the rev2 plan. They come from
the webhook-gateway investigation (Incident I1, below).

- **A1 — New blocking gate G5: webhook ingestion must survive a bulk edit.**
  - *Blocks:* rev2 step 2d (the date-tag strip, about 9,100 `products/update`
    events) and any other bulk product edit made by this phase.
  - *Evidence:* on 2026-08-29 a bulk edit of about 6,000 products produced
    about 22,000 `products/update` events.
    - preorder-service answered with Railway edge 502 and 429 responses.
    - The gateway gave up on 22,178 of them and never retried.
  - *Pass condition, at least one of:*
    - (a) the preorder-service webhook route acknowledges immediately and does
      the reclassification work asynchronously; or
    - (b) the strip is throttled to a rate proven safe in a pilot batch.
  - *Required in both cases:* a pilot batch shows **zero failed deliveries**
    to preorder-service in `public.external_deliveries`.
  - *Enforced in code:* extend the G3 guard in the strip script. After each
    batch, abort if `public.external_deliveries` has any `failed` row for the
    preorder-service target since the batch started.
- **A2 — The nightly reconciliation sweep is required, not optional.**
  - Webhook delivery to preorder-service is **not reliable**: 22,890 events
    were lost between 2026-04-27 and 2026-09-11, and none was replayed.
  - The sweep planned in rev2 §3.6 is therefore a correctness requirement for
    Move 1.
  - Direct-edit detection must not depend on webhooks alone.

---

## Incidents and data repairs

### I1 — webhook-gateway delivery failures (investigated 2026-09-21)

**Symptom.** `webhook-gateway` has **6,200 open GitHub issues**, all titled
"External Delivery Failure: <topic>". They are automated: one issue per
delivery that failed after retries.

**Source data.** `public.external_deliveries` and `public.webhook_logs` in the
webhook-gateway Supabase project, which holds the payloads.

**Failed deliveries by target**, all-time as of 2026-09-21:

| Target | Failed | Succeeded |
|---|---|---|
| preorder-service | 22,890 (2026-04-27 → 2026-09-11) | 121,546 |
| backorder-service | 53,081 (2026-06-18 → 2026-09-15) | 65,457 |
| used-books-service | 42 (ends 2026-06-17) | 43,021 |

**preorder-service failures by episode:**

| Date | Failed events |
|---|---|
| 2026-08-29 | ~22,180: 13,867 × 502 `upstream error`, 8,075 × 429 `rate limited`, 145 connection failures, 91 × 503 |
| 2026-05-10 → 05-11 | 672 |
| 2026-06-17 | 21 |
| 2026-06-08 | 7 |
| 2026-09-11 | 6 |

The response bodies come from Railway's edge, not the app.

**Cause of the 2026-08-29 burst:** a bulk edit touching about 6,000 products at
around 21:24 ET on 2026-08-28. The owner believes the source is
`supply-chain-service`; this is **not yet verified** against its commit
history.

**Impact on preorder data:**
- **Product classification: no lasting harm.**
  - 5,985 products lost at least one `products/update`.
  - 5,845 have been reclassified since, by a later update.
  - The remaining 140 are genuine non-preorders; none of their lost payloads
    carried the `preorder` tag.
- **Commitment ledger: 13 preorder orders lost events.** 11 needed repair; the
  other 2 (#80305, #80642) were already complete.
  - Mediterranean All the Way (active preorder, pub 2026-10-20): 3 open
    commitments were missing entirely.
  - 7 historical titles each had a line netting −1: the fulfillment was
    recorded but not the creation.
  - #80284 (Oteque) lost its create event, and its fulfillment was also
    unrecorded (see Landmine 14).
- **None of the 22,890 failed events was ever recovered.** No later success
  exists for the same event, and none was replayed.

**Resolution:**
- Ledger repaired: see R1.
- Gate G5 added: see A1.
- Gateway root causes recorded as Landmine 13.
- The 6,200 alert issues can be bulk-closed now that they are recorded here.
  That is owner-approved, and belongs to the webhook-gateway repo.

### R1 — ledger repair for 10 single-line orders (executed 2026-09-21)

**What was done.**
- 10 rows were inserted into `preorder.tracking` at 2026-09-21 19:23:54 UTC,
  one per lost `orders/create` event.
- Each was rebuilt from the original payload in `public.webhook_logs`, in the
  same shape the webhook handler writes: fresh `event_id`,
  `source_service='gateway'`, status `pending`.
- Headers carry `X-Repair-Source-Gateway-Event` = the original gateway event.
- `processing_notes` starts with `repair 2026-09-21:`.
- The ledger builder (a 5-minute cron) derived the ledger rows on its
  19:25 UTC run.

**Why it is safe to re-run.**
- The insert was atomic, with guards: exactly 10 source orders, each
  single-line, and no pre-existing tracking row.
- The ledger's own constraints block duplicates, notably
  `commitment_positive_once (order_id, line_item_id)`.

**Result, verified per line:**
- **Mediterranean All the Way:** #80289, #80292 and #80303 each now net +1,
  as open commitments.
- **Historical lines, each now netting 0:**
  - #80281 The Great Book of Chocolate
  - #80288 Eat (Like) the Rich
  - #80291 The Hot Dog Cookbook
  - #80295 Ammazza!
  - #80296 Jacques Pépin Complete Techniques
  - #80297 Beyond Peaks
  - #80300 The Noma Guide to Building Flavour
- The repaired rows carry the original order dates (2026-05-10/11), so they
  count in the correct presale windows.

**Find the repair rows:**

```sql
select * from preorder.tracking where processing_notes like 'repair 2026-09-21:%';
```

**Outstanding:**
1. **#80284 (Oteque, 7-line order)** is still **not** repaired.
   - Its Oteque line shipped, but the fulfillment was missing (Landmine 14).
   - The R2 backfill did not cover it: its net is +2, consistent with the
     pre-log residue described in Landmine 19, not with the multi-line bug.
   - Fold it into the Landmine 19 pass rather than hand-correcting it.
2. **Frozen lifecycle snapshots:** the 7 historical titles' presale totals are
   still one short each. Snapshots are write-once, and none were modified.
   Decide on recomputation with Landmine 14, which affects the same snapshots.

### I2 — Septime (English): open-line reconciliation (investigated 2026-11-24)

Read-only. Nothing was written. Run because the reissue (Landmine 20) needed a
defensible fulfilment count and three different numbers were in circulation.

**The numbers that disagreed:**

| Figure | Value | Where it comes from |
|---|---|---|
| All-time clean net | 25 | sum of `orders/create` + `orders/fulfilled` + `refunds/create` |
| Net since run 1 closed | 19 | the same sum restricted to after 2026-03-31 |
| Shopify inventory | −17 | the product's current oversell position |

All three are wrong as a fulfilment count, because netting hides the shape.
Per `(order_id, line_item_id)` the ledger holds **29 open lines, 29 units**,
plus **4 orphan fulfillments** (a `−1` with no matching create) which is how 29
nets down to 25.

**The 29 open lines, by era:**

| Era | Lines | Note |
|---|---|---|
| 2025-12-02 → 2026-03-30 | 10 | run 1; the March reconciler judged 9 of these phantom |
| 2026-04-06, 2026-05-11 | 2 | mid-year stragglers |
| 2026-11-16 → 2026-11-22 | 17 | the reissue campaign |

**The reissue campaign is 17 units, and that matches Shopify's −17 exactly.**
That is the demand the reprint has to cover.

The other **12 lines were stale**, not owed. Verified against the Shopify Admin
API on 2026-11-24: all 12 came back **`fulfilled`** — orders #70810 through
#80323 received their books. The ledger simply never recorded the fulfillments.

**CORRECTION — the first diagnosis here was wrong.** These were initially read
as lost `orders/cancelled` or `refunds/create` events, because the 2026-03-31
reconciliation had recorded `ledger_open_qty 9, shopify_open_qty 0, delta −9`
for this product and that is the Landmine 13 signature. The repair dry run
showed otherwise. The 12 split across **two different causes**:

| Fulfillments | Dates | Ledger state before R3 | Cause |
|---|---|---|---|
| 7 | 2025-12-02 → 2026-02-10 | no row at all | pre-log loss (Landmine 19) |
| 5 | 2026-03-04 → 2026-05-11 | **sibling lines of the same order recorded**, Septime's dropped | the multi-line bug (Landmine 14) |

`order_id` matched on all five of the second group, so those fulfillment events
**did arrive and were processed**. Septime's line lost to another product's line
under `ledger_tracking_unique`, which admits one ledger row per tracking row.
Four of the five are dated after 2026-03-06 and therefore fell inside R2's
window — see the gap recorded on Landmine 14.

The 4 orphan fulfillments (a −1 with no create) are the same loss in the other
direction and are **not** repaired; they belong to the Landmine 19 pass.

**Do not fulfil from the ledger.** Run
`scripts/verify_open_commitment_lines.py --product-id 6598890029189` first: it
reads each order from the Shopify Admin API and labels every open line `open`,
`cancelled`, `fulfilled`, `refunded`, `line_missing` or `order_missing`. Only
`open` is a customer waiting. The script writes nothing.

**Outcome:** repaired by R3, below. Septime's fulfilment count is **17**.

### R3 — Septime missing fulfillments (executed 2026-11-24, the Landmine 19 pilot)

**What was done.** 12 rows written to `preorder.tracking` at
2026-11-24 18:32:20 UTC by `scripts/repair_missing_fulfillments.py --apply`,
one per (fulfillment, line), from the I2 verification above. The standard
builder derived 12 `commitment_ledger` rows from them, each `delta_qty = −1`.

```sql
select * from preorder.tracking where processing_notes like 'repair 2026-11-24: R3%';
```

**Result, verified after the builder ran:**

| Measure | Before | After |
|---|---|---|
| Open lines | 29 (29 units) | **17 (17 units)** |
| Clean net commitment | 25 | **13** |
| Orphan fulfillments (unrepaired) | 4 | 4 |
| Rows touching any other product | — | **0** |

17 matches Shopify's −17 exactly.

**Why it wrote tracking rows and not ledger rows:** the R1/R2 principle —
`build_commitment_ledger.py` stays the only writer of `commitment_ledger`, so
its per-topic unique indexes remain what makes double counting impossible.

**Deliberate divergence from R2.** R2 stored the whole original order payload on
each repair row, which works only because `ledger_tracking_unique` caps one
ledger row per tracking row and `cl_unique_orders_fulfilled` rejects
already-present lines, so successive tracking rows land successive lines.
Correct, but it turns on insert ordering. R3 puts **exactly one line item** in
each payload, so the mapping is deterministic. The payload is synthesized rather
than replayed, because these fulfillments are absent from `public.webhook_logs`
— which is why they were lost.

**R3's rows are the only correctly-dated fulfillment rows in the table.** They
carry the true fulfillment timestamp; every other row carries the order's
creation time. See Landmine 22. Immaterial for these 12, all of which fall
before Septime's 2026-12-16 pub date either way.

**Idempotency proved in production.** The command was run twice. The second run
reported `0 to write, 12 already in ledger` and wrote nothing, exercising both
layers: the deterministic UUID5 `event_id` against `tracking`'s
`(event_id, line_item_id)` constraint, and `cl_unique_orders_fulfilled`.

---

## The authoritative auth contract (verified against `shopify_token.py`)

This is the one thing that has bitten multiple threads, so it is stated here as
the reference:

- Shopify Admin API auth is the **OAuth client-credentials grant**. Required env:
  `SHOP_URL`, `SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET`.
- `SHOPIFY_ACCESS_TOKEN` is **retired** and read by nothing in the Python
  services. Any doc, workflow, or script that references it as the auth
  mechanism is stale.
- Two entry points, same grant (see `shopify_token.py`):
  - **Async** callers → `get_token_manager()` / the canonical `ShopifyClient`
    in `shopify_client.py` (token injection, 401 refresh-retry, backoff).
  - **Sync** scripts / sync routes → `get_token_sync()` (returns a short-lived
    token; put it in the `X-Shopify-Access-Token` header).
- The version resolves in exactly one place: **`shopify_version.get_api_version()`**.
  It reads `SHOPIFY_API_VERSION`, then the legacy `API_VERSION`, then the code
  default (`2026-07` since rev2 Move 0.2). `tests/test_shopify_api_version.py`
  fails if any other Python file hard-codes a version or reads these env vars.
  In production, the `SHOPIFY_API_VERSION` variable on each Railway service
  **overrides** the code default.
- `SHOP_URL` must be the `.myshopify.com` host (e.g. `castironbooks.myshopify.com`),
  not the custom domain. Use `normalize_domain()` from `shopify_token.py`.

---

## Cross-service contracts

What other repos in the estate may and may not rely on. Stated here because
these have each been proposed and nearly actioned by a sibling service that
could not see the coupling from its own side.

### C1 — the `preorder` tag is retained on purpose and is NOT a cleanup target (ruled 2026-11-24)

**Proposed by supply-chain-service, 2026-11-24:** its backorder tracker skips
titles tagged `preorder`, so it was missing genuinely oversold released books.
It offered to bulk-remove the tag from the 204 tagged titles whose release date
has passed. **Declined.** The tracker change was accepted instead.

**Why the tag stays.** It is the only signal distinguishing *a book that was a
preorder* from ordinary backlist stock. Collection membership — not the tag —
means "currently selling as a preorder," and collection membership is what
drives the rewards system. A correctly-released title therefore looks exactly
like the state that invited the cleanup: tag present, collection removed, date
passed. `_is_historical_preorder` **requires** the tag (errata E5 lists all six
gated predicates).

**What removal would have cost**, measured 2026-11-24:
- 202 products reclassify `historical_preorder` → `not_a_preorder_product`.
- `vw_reportable_preorders` filters on `status = 'historical_preorder'`, so all
  **188 rows empty out** — that is NYT bestseller-list reporting eligibility.
- **80 open lifecycle snapshots** sit on `historical_preorder` titles and would
  be orphaned mid-flight, on top of the Landmine 19 residue.
- The 2 titles still in the collection would flip to `anomaly_missing_tag` —
  the opposite of cleanup.

Nothing in this repo writes or removes the `preorder` tag (the only
`tagsAdd`/`tagsRemove` calls are for `intl-solo`), so it will never clean
itself up, and the apparent mess is not drift. Retirement is Move 3's job, and
Move 3 introduces the DB-owned replacement signal **before** the tag comes off.

**The contract for consumers.** Do not key preorder behaviour on the tag or on
tag-plus-date. Read `preorder.product_status.status`, which already folds in the
date, the collection and the hold:

| Classification | Treatment |
|---|---|
| `active_preorder`, `early_stock_arrival` | ignore — negative inventory here is the preorder mechanism |
| `historical_preorder` | released; normal stock rules apply |
| `anomaly_stale_collection` | released but still in the collection; **ours to fix** — report it to us |
| `hold_active = true` (`vw_preorder_products`) | ignore regardless of date — an explicit hold deliberately keeps the title selling past release |

The hold column is the case a date-based rule cannot see. There were no live
holds on 2026-11-24, but the mechanism is in production.

**A date rule also false-positives on release day.** Titles release with
negative inventory by design and stock lands at or shortly after the date. On
2026-11-24, *Biscuits* sat at −87 with a release date of that day; a plain
"date has passed" rule reports it as an 87-unit backorder the next morning. The
discriminator is `first_positive_inventory_at`: stock arrived **and** inventory
still negative means a real reorder need; no arrival recorded means the title is
still awaiting its first shipment.

### C2 — two traps in reading our tables (recorded 2026-11-24)

Both were found while answering C1 and both would have silently produced wrong
numbers in a consumer.

- **`vw_preorder_products.inventory` is `GREATEST(inventory, 0)`.** It can never
  show a negative, so it is unusable for oversell depth. 9 tagged products had
  negative inventory on 2026-11-24; the view showed 0 for every one of them.
- **`product_status` is event-driven, not a live mirror.** 184 of the 211 tagged
  rows were last classified more than two days earlier. Consumers should take
  **classification** from us and **inventory** from Shopify.

Also: `override_status` is dropped from `vw_preorder_products` and
`vw_preorder_release_queue` by the staged Move 1g migration. Consumers must
select named columns, not `*`, and must not bind to it.

### C3 — edelweiss-service compares our operational date against a bibliographic one (found 2026-11-30)

**Symptom.** The daily "Pub Date Mismatches" digest flagged both reissues as
`major` / `moved_earlier`:

| Title | ISBN | Ours | Edelweiss | Delta |
|---|---|---|---|---|
| Septime (English) | 9781838662202 | 2026-12-16 | 2021-11-10 | −1862 d |
| A Very Serious Cookbook: Contra Wildair | 9780714876023 | 2026-12-07 | 2018-10-25 | −2965 d |

**Both services are correct.** Those are the editions' real publication dates.
The 2026-11-24 ruling made `effective_pub_date` the **reissue availability
date** (Landmine 20), so permanent divergence from Edelweiss is now expected
for a reissue, and the verifier has no concept of one.

**Where it reads from.** `workers/pubdate_verifier.py` in `edelweiss-service`
calls `fetch_active_preorders()`, which selects
`preorder.product_status` where `status = 'active_preorder'`, then passes our
`effective_pub_date` through as `shopify_pub_date`. **It is not reading Shopify
at all** — the column name is a misnomer; it is reading the very field we
repurposed. ISBN comes from `metadata_snapshot.isbn`.

**Resolving the rows in SQL does NOT work.** `PubDateDiscrepancy.to_insert_dict()`
includes `"status": self.status`, the dataclass default is `"open"`, and
`cache/supabase.py` upserts that payload `on_conflict="product_id"`. So every
run rewrites `status` back to `open`. `resolved_by` and `resolved_at` are NOT in
the payload, so a suppressed row comes back as `open` **carrying a stale
resolution** — which is also why no resolved-but-still-diverging row has ever
existed in the table to learn from.

Confirmed in production: rows 74 and 75 were resolved 2026-11-25, and on
2026-11-30 they were `open` again with `detected_at` advanced to that morning.

**The fix belongs in edelweiss-service**, and there are two, not mutually
exclusive:

1. **Make `dismissed` sticky.** The schema already allows
   `status IN ('open','resolved','dismissed')`, which reads as intent:
   `resolved` = dealt with and may legitimately re-open on a fresh slip,
   `dismissed` = never tell me again. Skip the upsert (or omit `status` from the
   payload) when the existing row is `dismissed`. Generic, and useful well
   beyond reissues.
2. **Exclude declared reissues** in `fetch_active_preorders()`. The signal is
   live: `preorder.vw_run_state.has_prior_closed_run`. That service already
   holds a service-role client on the `preorder` schema, so it needs no new
   access.

Verified before recommending: `where has_prior_closed_run` returns exactly
those two products and nothing else, and **all 20 genuine historical mismatches
in the table have `has_prior_closed_run = false`**, so excluding on it cannot
mask a real problem.

**Do not "fix" this by moving `effective_pub_date` back.** That would re-break
classification, the dashboard and the hold semantics for the sake of one
digest.

#### C3 follow-up, same day: the edition date, and a drift nobody caught

edelweiss-service implemented both fixes (sticky `dismissed`; reissue exclusion
via `has_prior_closed_run`) and asked for a **per-run edition publication date**
so a reissue can be compared against its own edition rather than skipped,
removing the blind spot the exclusion creates. Shipped as
`db/migrations/2026_11_edition_pub_date.sql`:
`preorder_run.edition_pub_date` + `edition_pub_date_source`, surfaced as
`vw_run_state.current_run_edition_pub_date` / `prior_run_edition_pub_date`
(columns 23-24; 1-22 unchanged in position).

**Septime appeared to have three conflicting original dates. It did not** — they
are three different kinds of thing:

| Date | What it is |
|---|---|
| 2021-08-25 | `run_started_on`, the first recorded order. **Not a publication date**, and the note said so. |
| 2021-10-20 | **Our** `pub_date` metafield before the retired override moved `effective_pub_date` to 2025-09-30. |
| 2021-11-10 | **Edelweiss's** publication date for the ISBN. |

Edelweiss wins: it is the authority on publication dates, which is the premise
of the verifier that raised the question.

**The finding underneath it.** Both titles carried a stale pub date for years
and nothing caught it — ours said 2018-10-12 against Edelweiss's 2018-10-25
(13 days), and 2021-10-20 against 2021-11-10 (21 days). **Septime's drift hid
behind the override**: it moved `effective_pub_date` to 2025-09-30, after which
the title sat as `historical_preorder`, and the verifier only checks
`active_preorder`. Retiring the override (Move 1) removed that mask. Worth
noting as a benefit of Move 1 that was not among its stated reasons.

`edition_pub_date` is a property of the **edition**, not the run: a same-ISBN
reprint is the same edition, so every run of a product carries the same value.
It lives on `preorder_run` so that a future reissue under a new ISBN has
somewhere to put its own. Seeding from Edelweiss makes the verifier's first
comparison pass trivially; that is intended — thereafter it detects Edelweiss
changing its record.

#### C3 CLOSED both sides, 2026-11-30 (edelweiss-service PR #1, `c724abe`)

Their side shipped the same day:

- **Lifecycle is sticky.** `status` is no longer written on an update. An open
  row refreshes; a resolved row is left alone while both dates hold and
  re-opens with `resolved_by`/`resolved_at` cleared if either moves; a
  dismissed row is never updated or reported again.
- **Reissues compare against the edition date.** Where
  `has_prior_closed_run`, Edelweiss is checked against
  `current_run_edition_pub_date` rather than `effective_pub_date`. Match →
  grey "Expected divergence" section, which alone never sends mail. Differ →
  red "Edition date mismatch" and mail, repeating daily until
  `preorder_run.edition_pub_date` is corrected **on our side**. No edition date
  stored → listed as "not stored". Reissue results never reach
  `pubdate_discrepancies`.
- **Fail-open kept.** If `vw_run_state` cannot be read, reissues are checked as
  ordinary titles and the subject and body say the filter was unavailable.
- **Both `/resolve` and `/dismiss` now require `x-admin-key`.** The Landmine 9
  shape is gone from that router.

They confirmed our seeded edition dates against their own cache exactly
(9780714876023 → 2018-10-25, 9781838662202 → 2021-11-10, scraped 2026-11-30),
and that view columns 1-22 are unchanged with 23-24 appended.

Rows 74 and 75 were **dismissed** through the new route at 16:53 UTC —
`dismissed`, not `resolved`, because the divergence is permanent and a
dismissed row is never written again. The route overwrote `resolved_by` with
`admin`; the reissue explanation was restored alongside the actor. Pass
`?dismissed_by=` next time.

**Two standing items this creates for us:**

1. An **edition-date mismatch is fixed on our side**, in
   `preorder_run.edition_pub_date`. Their digest will repeat daily until it is.
2. **If we rename `has_prior_closed_run` or `current_run_edition_pub_date`, or
   change what either means, their verifier breaks.** Those two columns are now
   a cross-service interface, not an internal detail.

**Known limit on their side:** updating a row reads its status and then writes,
as two steps. Safe only while one verification run happens at a time.

**Tomorrow's 10:00 UTC run is the first against live Edelweiss.** Expected:
both reissues in the grey section, and no email if nothing else differs. It
also doubles as the **edelweiss scraper observation** that the credential doc's
outstanding item 3 waits on before legacy keys can be deactivated on
`pbkawfoohgjlwxbcteil` — use the edge-log query in that doc.

### Open thread

supply-chain-service counted 215 tagged products; we classify 211 (202
historical, 5 active, 2 `anomaly_stale_collection`, 2 early stock). The gap is
probably drafts or unpublished products. Diff the product IDs when convenient —
it is not blocking either side.

Two of the six oversold titles it surfaced were ours: *A Very Serious Cookbook:
Contra Wildair* (−88) and *Septime (English)* (−17). Both read
`anomaly_stale_collection` when C1 was written, and **neither was a cleanup
case**. They are limited reissues of out-of-print editions, taking preorders
now. Both were re-dated to their reissue dates on 2026-11-24 and are
`active_preorder`; see Landmine 20. The classification contract above is
unchanged by this and handles them correctly — a consumer keying on
`active_preorder` ignores them, which is right, because their negative
inventory is preorder demand and not a backorder.

---

## Live code landmines (not docs — actual stale references in the repo)

Found via `grep SHOPIFY_ACCESS_TOKEN` across the repo while building this file.
These are **active**, not just documentation errors.

### Landmine 1: dead weekly-report workflow and scripts (retire, do not repair)

**Owner-confirmed 2026-09-19:** the weekly report is an earlier phase of this
service that was allowed to decay. It is not produced.

The pieces:
- `.github/workflows/weekly_release_engine.yml` (Sundays 10:15 UTC) runs the
  root `weekly_release_engine.py --mark-reported`.
- It passes the retired `SHOPIFY_ACCESS_TOKEN` and the legacy `API_VERSION`
  secret. It does not pass the `SHOPIFY_CLIENT_ID` / `SHOPIFY_CLIENT_SECRET`
  that `get_token_sync()` requires.

GitHub Actions history shows **all 13 recorded runs failed**, weekly from
2026-03-22 to 2026-06-14, with **no runs since**. The step-level error could
not be read (rate-limited), and neither could whether the workflow is now
disabled.

`services/weekly_release_engine.py` is part of the same dead phase. Nothing
imports it; two comments reference its logic.

**Not affected:** `preorder.release_state` is still written by the live flow:
- `routes/admin_preorders.py` upserts it.
- `routes/admin_nyt.py` and `jobs/nyt_reporter.py` set `nyt_uploaded_at`.

Last write was 2026-09-14. Views reading it: `vw_preorder_products`
(`released_to_reporting`), `vw_candidate_release_base`,
`vw_reportable_preorders`.

**Needs:** a dedicated cleanup PR that retires the workflow and both
weekly-engine scripts. Confirm each is unreferenced first. Deleting the
workflow file prevents it from being re-enabled by accident.

### Landmine 2: `audit_preorder_product.js` (Node) reads retired env

Reads `process.env.SHOPIFY_ACCESS_TOKEN` and `SUPABASE_SERVICE_KEY` (the old
Supabase key name; standard is `SUPABASE_SERVICE_ROLE_KEY`). Node was the
deferred track in the token migration. This script will not authenticate as-is.
It also hard-codes Admin API version `2025-01`, which is outside Shopify's
support window. As a `.js` file it is not covered by the Python version guard.
**Needs:** the Node token-factory pattern (client-credentials) noted in the
migration runbook, or retirement if unused.

### Landmine 4: the alignment audit does not mirror the orchestrator

`audits/shopify_alignment_audit.py` builds `ClassificationInput` without
`has_inventory_arrival`, so the field defaults to `False`. Its "expected" status
is therefore wrong for any title with an arrival record, including early stock,
stale collection, PDP cleanup and delayed import. **Needs:** a shared input
builder, scheduled as rev2 Move 0.4.

### Landmine 6: dead, broken override write path

`override_service.update_override_date_and_reclassify` has no route. If it were
called, it would fail, because it upserts `updated_by`, a column
`preorder.product_overrides` does not have. The table holds one junk row
(product `12345`). **Needs:** removal with the table, scheduled as rev2
Move 1g.

### Landmine 7: `pubdate_history` exists only in production

No migration in `db/migrations/` creates `preorder.pubdate_history`. It was made
out-of-band. **Needs:** a baseline migration capturing the live DDL, scheduled
as rev2 Move 0.6.

### Landmine 13: webhook delivery to preorder-service is lossy (found 2026-09-21)

See Incident I1 for the evidence.

**Contributing causes:**
- **preorder-service does the work inside the request.**
  `routes/webhooks.py::_handle` awaits the full reclassification: two Shopify
  fetches, classification and DB writes, before responding. Under a burst,
  Railway's edge returns 502 and 429.
- **The gateway does not retry effectively or replay.**
  - `external_deliveries.attempt_count` is always 0, although the issue text
    says "Attempt: 3".
  - No failed delivery has ever been replayed.
- **The gateway sends an empty `X-Gateway-Event-ID`.**
  - The handler falls back to a random UUID.
  - So preorder-service cannot recognize a redelivered webhook.
  - Only ledger constraints prevent double-counting.
- **The gateway opens one GitHub issue per failed delivery.** That produced
  6,200 open issues.

**Needs:**
- In preorder-service: fast-acknowledge the webhook and process it
  asynchronously. This is gate G5, A1.
- In webhook-gateway, a separate repo: working retries and replay, a real
  event ID header, and aggregated alerting instead of one issue per failure.

### Landmine 10: import-time env reads, and admin-auth outliers

**Import-time env reads.** Five routers call `create_client(...)` at import
instead of using the lazy `services/supabase_client.get_client()`:
- `admin_preorders`
- `admin_nyt`
- `admin_shipping`
- `admin_tagger`
- `admin_cleanup`

Four jobs read required env with `os.environ[...]` at module level:
- `mailtrap`
- `order_tagger`
- `nyt_notifier`
- `nyt_reporter`

As a result, `import main` needs a full environment. Tests accommodate this in
`tests/conftest.py` (PR #25). Production is unchanged.

**Admin auth outliers.** The five `admin_*` routers are consistent:
`X-Admin-Token` checked against `PREORDER_ADMIN_TOKEN`, matching `CLAUDE.md`.
Each keeps its own copy of `require_admin_token`. The outliers are:
- `internal_events` uses `x-admin-key` checked against `PREORDER_ADMIN_TOKEN`.
- `reclassify` uses `x-admin-key` checked against `RECLASSIFY_ADMIN_KEY`.

**For rev2 Move 1c:** the new pub-date endpoints follow the `admin_*`
convention.

**Needs:** a separate cleanup: lazy clients and a single shared admin-auth
dependency. It is not blocking.

### Landmine 11: shipping-profile system vs. market-driven shipping (hard deadline 2027-07-01)

Shopify is moving merchant shipping configuration out of delivery profiles and
into Markets ("market-driven shipping"). Source: the Shopify upgrade guide,
`shopify.dev/docs/apps/build/orders-fulfillment/market-driven-shipping/upgrade-your-app`,
read 2026-09-19. Shopify labels the dates as targets that may shift.

**Timeline:**
- **2026-10-01:** merchants can opt in. Shopify does not move a merchant
  automatically until it confirms the merchant's apps are compatible.
  **Manual opt-in before the app is upgraded causes breakage.**
- **2027-07-01:** market-driven shipping is on for **all** shops.

**Failure mode on a migrated shop:**
- Merchant-owned `deliveryProfile(s)` reads may return a stale snapshot.
- `deliveryProfileCreate`/`Update`/`Remove` writes on merchant profiles may
  **succeed with no error but change nothing**.
- App-owned delivery profiles are unaffected.
- Shopify's test: anything that targets a profile not created by your app is a
  merchant-profile interaction.

**Exposure of `services/shipping_profiles.py`:**
- It **reads** all profiles, including the merchant default.
- It **clones carrier config** from a reference profile
  (`SHIPPING_REFERENCE_PROFILE_GID`, likely merchant-owned).
- It **creates and repurposes** week profiles.
- Whether the week profiles count as app-owned in Shopify's model is **not yet
  verified**.

**Detection:** `shop { features { marketDrivenShipping } }`. The smoke script
reports it; this is informational and never blocks. Checked 2026-09-21 and
2026-09-22: `marketDrivenShipping=False`.

**Resolved 2026-12-07:** code moved to app-owned profiles only (PR #76),
verified on the preview dev store, and Shopify's compatibility attestation
submitted. Detail: `docs/market_driven_shipping.md`; kal-ops PRE-007 (#19).
The text below is the original record.

**Plan:** `docs/market_driven_shipping.md` (2026-12-07), tracked as kal-ops
PRE-007 (#19). The merchant rollout began 2026-10-01, so a manual opt-in would
break us now.

**Needs:**
1. **Now:** no one opts the shop into market-driven shipping.
2. **Plan a migration before 2027-07-01.** Shopify recommends an app-owned
   delivery profile ("app-profile integration"), which can use `coversAllItems`.
   Test it on a dev store with the feature preview.
3. **Submit Shopify's compatibility attestation** once migrated.

This is independent of the API version bump. It is triggered by shop state, not
by version.

### Landmine 15: `Publication.name` is deprecated (`shopify_cleanup`)

`services/shopify_cleanup.py::PRODUCT_CLEANUP_STATE_QUERY` (operation
`ProductCleanupState`) requests `resourcePublicationsV2 { publication { id name } }`.

**Evidence:** the 2026-09-21 smoke run received an
`X-Shopify-API-Deprecated-Reason: Publication.name` header on **both** `2025-10`
and `2026-07`. So this predates the version bump; the 2026-01 → 2026-07
release-note review did not cover it. The field still works at `2026-07`.

**Risk: low.** The cleanup logic decides everything from the publication **ID**
(`CATCH_ALL_PUBLICATION_GID`). `name` is only copied into the returned
`publications` list for display.

**Needs:** migrate to the replacement documented by Shopify. Verify it in the
current docs at fix time; it is not assumed here. Then rerun
`scripts/smoke_shopify_api_version.py`; the deprecation header should
disappear.

### Landmine 16: other live repos share the 2026-10-16 API-version deadline

This is a separate org-wide sweep, not part of the pub-date phase. Status
below is owner-confirmed on 2026-09-19.

**Live**, so check each repo's Shopify usage and version setting:
- `webhook-gateway`
- `admin-dashboard`
- `supply-chain-service`
- `damaged-books-service` (code default `2025-10`)
- `sr-ops-suite` (code default `2025-10`; its `docs/SHOPIFY_API_VERSIONING.md`
  lists a worker and the admin-dashboard backend)
- `request-service` (code default `2024-10`)
- `door-list`
- `edelweiss-service`
- `backorder-service`

Code defaults matter only where the env var is unset. The org code search
matched the literal `admin/api`, so repos that build URLs differently were not
covered. The sweep needs its own inventory.

**Dead or dormant**, so ignore:
- `NYT_weekly_and_preorder_release`
- `preorder-slack-status`
- `setwise_inventory_manager`
- `shopify-reports`
- `used-books-automation`
- `ISBNFinder`
- `preorder-dashboard`
- `sandbox`
- `shopify-packingslip-enhancements`
- `events-directory`
- `kal-shipping`
- `weekly-nytimes-poaudit-reporting`
- `request-mgmt`
- `my-test-app`

**Deadline:** `2025-10` stops being accessible at **2026-10-16 15:00 UTC**.
For each live repo, confirm which version each deployed service actually
requests. preorder-service's own bump is done (see the resolved Landmine 3).

### Landmine 17: `inventory_item_map` is stale (low priority — no current impact)

`preorder.inventory_item_map` was last updated **2026-03-02**. Of the 205
preorder-family titles, **72 are missing from it**, including many active
preorders (checked 2026-09-22). It is filled by
`populate_inventory_item_map.py`, which nothing runs on a schedule.

**No current impact.** Arrival records have two writers, and only one uses the
map:
- `persistence.persist_inventory_arrival`, called by the orchestrator during
  classification. This is the live webhook path; it resolves the product
  through Shopify and needs no map.
- `build_inventory_arrival.py`, a job that looks the product up **via the
  map** (`MAP_LOOKUP_SQL`).

Checked 2026-09-22: **zero** preorder-family titles have stock on hand but no
arrival record, mapped or not. The live path covers them.

**Needs:** nothing urgent. Either re-run the populate script and schedule it,
or retire the map-based job if the live path fully supersedes it. Decide before
anything new is built on the map, since arrival records gate
`has_inventory_arrival` and lifecycle closure.

### Landmine 18: the classifier's clock is the container's, not ET

`classification/engine.py` calls `date.today()`, which is the container's local
date — UTC on Railway unless TZ is set. The rest of the system is explicitly
Eastern:
- `lifecycle_snapshotter` freezes cohorts at ET midnight,
- reporting week bounds are ET,
- `services/hold_service.py` and `vw_preorder_products.hold_active` evaluate
  hold expiry in ET,
- the admin-dashboard evaluates dates in ET.

**Consequence:** between roughly 8pm and midnight ET, the engine's "today" is
already tomorrow. A pub date therefore "passes" for classification several
hours before it passes for everything else. No incident has been traced to
this, and hold expiry is immune because it is evaluated in ET on both sides.

**Needs:** decide deliberately. Either set `TZ=America/New_York` on the
services (simple, affects everything at once) or pass an explicit
`today_et()` into the engine (narrow, testable, and keeps the engine pure).
Do not fix it piecemeal, which would create exactly the half-ET state this
entry describes.

### Landmine 19: ~500 units of pre-log commitment residue

After the Landmine 14 fix and the R2 backfill, **64 lifecycle snapshots remain
open** with a positive commitment: the affected titles carry +3,878 created
against −3,384 fulfilled. Most are small — 46 are 7 units or fewer — but the
largest are Franco Pepe (+76) and Eat (Like) the Rich (+56).

**This is NOT the multi-line bug.** That is fixed forward and backfilled. The
dates point elsewhere: for these titles, 289 `orders/create` rows and 267
`orders/fulfilled` rows pre-date **2026-03-06**, where gateway payload history
begins, plus 76 units of `orders/create_backfill`, all pre-log.

**Likely causes**, none recoverable from gateway data:
- orders created before the logs and fulfilled before them too,
- cancellations or refunds outside the logged window,
- backfilled creates whose matching fulfillments were never logged.

**Needs:** a deliberate pass reading order history from the Shopify Admin API
rather than `public.webhook_logs` — a different exercise with a different risk
profile, and worth its own dry run. R1's outstanding order #80284 (net +2)
belongs to this pass.

**The pilot for that pass has run.** Repair R3 cleared 12 stale lines on
Septime (English) on 2026-11-24 — 7 of them this landmine's pre-log loss, 5 the
multi-line bug. `scripts/verify_open_commitment_lines.py` (read-only) and
`scripts/repair_missing_fulfillments.py` (dry run by default) are the two tools,
and R3 is the worked example of using them. The sweep that should have caught
this has not run since 2026-03-31; see Landmine 21.

**Still in scope:** Septime's **4 orphan fulfillments** — a `−1` with no
matching create, the same loss in the other direction — which R3 deliberately
did not touch, plus whatever the same per-line check finds on the other 63
titles. Note R2's selection gap recorded under Landmine 14: this pass must
select per **line**, not per fulfillment, or it will repeat R2's miss.

**Until then:** open commitments on long-settled historical titles may read a
few units high, and those 64 snapshots will not close on their own.

### Landmine 20: one lifecycle per product, so a reissue has nowhere to live (found 2026-11-24)

**The case.** Two out-of-print titles are being reissued on a limited basis and
are taking preorders now: *A Very Serious Cookbook: Contra Wildair* (88 units in
eleven days) and *Septime (English)* (17 units). Both are the **same Shopify
product and the same ISBN** as the original run — the publisher is reprinting an
edition, not issuing a new one. So one product now carries two commercial runs.

**The model has no room for that.** `preorder.lifecycle_snapshot` is
`PRIMARY KEY (product_id)`: one lifecycle row per product, forever.

**Three consequences, in order of severity.**

1. **The release engine silently zeroes the reissue's presale cohort.**
   `services/weekly_release_engine.fetch_banked_presales` prefers
   `lifecycle_snapshot.presale_commitment_total` and falls back to the ledger
   **only when the snapshot is missing**. Septime's snapshot exists and holds
   `0` (run 1 closed 2026-03-31), so a queued reissue release reads **0 banked
   presales** against real demand. Contra Wildair has no snapshot, falls back to
   the ledger, and is correct. The hazard is latent: candidates come from
   `preorder.release_state`, so it fires only once a person queues the title.
2. **The snapshot never regenerates.** `fetch_snapshot_candidates` filters
   `and ls.product_id is null`, so a product that already has a row is never
   reconsidered. Run 2 gets no frozen cohort, ever.
3. **The ledger has no run boundary either**, so the cohort cannot simply be
   recomputed. `compute_presale_commitment_total` sums every clean topic before
   ET midnight of the pub date with no notion of which run an order belongs to.
   Archiving Septime's closed row and letting the snapshotter rebuild would
   freeze **25** — run-1 stragglers included — not the 17 that is the reissue.
   See I2 for how far apart those numbers are.

**No data-loss risk.** `insert_snapshot` is `on conflict (product_id) do
nothing` and `mark_closed` writes only `where lifecycle_closed_at is null`, so
run 1's record cannot be clobbered by anything the snapshotter does.

**What was done 2026-11-24, and why it was enough for now.** Owner ruling:
`effective_pub_date` carries the **reissue availability date**, with the
original publication date left on the record in the date tag and in
`pubdate_history.old_effective_pub_date`. Both titles were re-dated to future
dates (Contra Wildair 2026-12-07 by a direct Shopify edit, Septime 2026-12-16
through `PUT /admin/preorders/{id}/pub-date` so it recorded as `ui_change` with
a write intent). A future pub date classifies both `active_preorder` through the
standard path, which cleared `anomaly_stale_collection` and removed a dashboard
instruction to pull them from the Preorder collection — which would have killed
the incentive the campaigns run on. **No hold was needed**; the explicit-hold
mechanism only matters while the date is in the past.

**Standing constraints until the model changes:**
- **Do not queue Septime for release.** Banked presales read 0.
- Septime will never get a run-2 snapshot, so its reissue has no frozen cohort.
- Open commitment in the ledger stays correct for both, so dashboards reading
  current commitment are fine.
- Both products' description HTML may still state the old date: the bulk
  importer writes a release-date sentence into the body, and the pub-date
  endpoint does not touch it (it warns about this in its response).

#### Partial mitigation shipped 2026-11-24: `preorder.vw_run_state`

Septime made this landmine visible in the UI, which is what prompted the
mitigation. Its dashboard row read **Live Presales 47, Est. Presales 454,
Data Confidence "estimated", Reporting Status "Reported", `lifecycle_closed`
true** — every one a run-1 fact, on a title that is an `active_preorder` with 17
units committed to a reissue. Two fields were not merely stale but
self-contradictory: `lifecycle_closed` true on an active preorder, and
`arrival_timing` `early_arrival` for stock that landed **ten months before** the
pub date. `Live Presales 47` is not even purely run-1: the cohort window in
`vw_live_presale_metrics` is `[2026-02-11, pub_date)`, so re-dating the title to
2026-12-16 **expanded** the window and pulled both runs into one figure.

The danger was not cosmetic. A person seeing "Reported" beside an active
preorder may queue it for release, and `fetch_banked_presales` prefers the
closed snapshot's `presale_commitment_total` — which is **0**.

`db/migrations/2026_11_run_aware_read_layer.sql` adds
**`preorder.vw_run_state`**, which separates the two runs:

| Column | Meaning |
|---|---|
| `has_prior_closed_run` | a closed lifecycle whose pub date now postdates its own closure — only possible if the title was re-dated for a new run |
| `current_run_started_at` | the boundary the current-run figures are scoped from; null means all history |
| `prior_run_presale_total`, `prior_run_reported` | **null unless there is a prior run**, so a consumer cannot show them as current by accident |
| `current_run_open_lines` / `_units` / `_orders` | netted per **line**, scoped to the current run |
| `current_run_reported` | reported *within* the current run — the field that stops a reissue inheriting the prior badge |
| `orphan_lines` | negative-net lines: a fulfillment or refund with no create (Landmine 19 / I2) |
| `inventory_unclamped` | the real inventory, not `GREATEST(x, 0)` (contract C2) |

Verified on creation: Septime reads `has_prior_closed_run` true,
`prior_run_reported` **true**, `current_run_reported` **false**, 17 open lines /
17 units, `inventory_unclamped` −17. Contra Wildair, which has no prior run,
reads 87 lines / 88 units with every prior-run column null. Both match the
independent `verify_open_commitment_lines.py` run exactly. 211 rows, **1**
title currently run-aware.

**A new view rather than columns on `vw_preorder_products`**, because the staged
Move 1g migration does `create or replace view preorder.vw_preorder_products`
and would silently drop added columns the moment it is applied. A separate view
is order-independent against that migration and reverses with one
`drop view`.

**What it does NOT fix.** A second run still has no frozen cohort, so
`fetch_banked_presales` still reads 0 for Septime and **the instruction not to
queue it for release stands**. This makes the read layer honest; the run model
below makes the data correct.

**It also quantified Landmine 19's other direction:** 699 orphan lines across 84
titles, now queryable as `where orphan_lines > 0` instead of estimated.

#### Declared runs, 2026-11-24: `preorder.preorder_run`

**The derived signal was incomplete, and the owner spotted it.** It keys on a
closed lifecycle whose pub date postdates its own closure, which caught Septime
and **cannot** catch *A Very Serious Cookbook: Contra Wildair* — also a limited
reissue, whose original run was 2018, before this system existed. No snapshot,
nothing to derive from. Septime was visible only by the accident of having a
recorded prior run.

**Inference was measured and rejected.** The whole of `pubdate_history` holds 5
forward date jumps over a year, across 3 products:

| Title | Jump | `change_source` | Reissue? |
|---|---|---|---|
| Contra Wildair | 2018-10-12 → 2026-12-07, 2,978 d | `shopify_direct_edit` | yes |
| Septime | 2021-10-20 → 2025-09-30, 1,441 d (×2) | `override_date`, `override_migration` | no — the retired override, then the Move 1d fold |
| Septime | 2025-09-30 → 2026-12-16, 442 d | `ui_change` | yes |
| Animal, Vegetable, Junk (pbk) | 2021-02-02 → 2022-04-26, 448 d | `shopify_pub_date` | **no — false positive** |

Two of five are bookkeeping, one is a false positive on a
`not_a_preorder_product`, and `change_source` cannot rescue the heuristic
because the one genuine reissue is labelled `shopify_direct_edit` — what any
unmanaged edit gets.

**This repo settled the principle once already.** The inferred delayed-import
hold was replaced on 2026-10-15 with an explicit, expiring hold, on the ruling
that "that inference is wrong." A reissue is the same kind of thing: a
commercial decision somebody makes, not a shape in the data.

`db/migrations/2026_11_preorder_run.sql` adds
**`preorder.preorder_run (product_id, run_no, run_started_on, label, note,
predates_system)`** — run identity, the first half of the model below, without
re-keying `lifecycle_snapshot`. `vw_run_state` became **declaration-first**:
a declared run wins, the closed-lifecycle signal remains as a fallback so an
undeclared reissue is still caught, and `run_source` says which
(`declared` / `derived` / `none`).

**`has_prior_closed_run` was broadened, not redefined.** It was only ever false
for Contra Wildair because the prior run was invisible to us; that run happened
and did close. The column now means what its name says, so **the dashboard
badges both titles with no frontend change**.

`predates_system` is the honest part: when a prior run predates the system,
`prior_run_presale_total` and `prior_run_reported` are **NULL, not 0/false**.
We cannot say that 2018 run went unreported — only that we have no record.

**Scope (owner, 2026-11-24):** table and view only, rows declared in SQL. No
admin endpoint until a third title needs one; holds got theirs the same way.

**Verified after applying.** Both titles `run_source: declared`,
`current_run_no: 2`, `has_prior_closed_run: true`. Contra Wildair:
`prior_run_predates_system: true` with both prior-run figures null, and its own
88 units unchanged. Septime: `prior_run_presale_total: 0`,
`prior_run_reported: true`, 17 units unchanged — the ET-midnight boundary
(2026-03-31 04:00 UTC) moved 11 hours earlier than the derived one
(15:05 UTC) and changed nothing, since no clean-topic row falls between. View
columns 1–16 are unchanged in position; 17–22 appended. 211 rows: 2 declared,
0 derived, 209 none.

**Unchanged by this:** a second run still has no frozen cohort, so
`fetch_banked_presales` still reads 0 and **Septime must still not be queued
for release.**

#### Reissue holds set 2026-11-30 (pre-emptive)

`jobs/pub_date_transition.py` sweeps every product whose `effective_pub_date`
has passed and whose status is not settled, and forces reclassification. Both
reissues were future-dated, so on **2026-12-07** (Contra Wildair) and
**2026-12-16** (Septime) they enter that sweep. If the reprint has slipped and
the title is still in the Preorder collection — which the owner's customer
experience ruling requires, with the preorder copy — it reclassifies straight
to `anomaly_stale_collection`: the same false alarm cleared on 2026-11-24, plus
a dashboard instruction to pull a live campaign from the collection.

Explicit `awaiting_stock` holds were set for both, expiring 30 days past each
ship date. A hold makes the sweep a no-op and costs nothing if stock lands on
time.

| Product | Ships | `hold_until` | Committed at the time |
|---|---|---|---|
| A Very Serious Cookbook: Contra Wildair | 2026-12-07 | 2027-01-06 | 93 units |
| Septime (English) | 2026-12-16 | 2027-01-15 | 19 units |

Verified `hold_active: true` for both. **These expire** — if a reprint slips
past the hold, the anomaly returns, which is the mechanism working as designed
rather than a bug. Both campaigns were still selling: Contra Wildair went
88 → 93 units and Septime 17 → 19 between 2026-11-25 and 2026-11-30.

#### Proposed model: run-scoped lifecycle (NOT built — do not build yet)

Owner ruling 2026-11-24: reissues are **likely but unconfirmed** as a recurring
line. Fix these two by hand, record the design, build when a third title
appears. Recorded now because the shape was worked out while the evidence was in
front of us, and it will not be next time.

The requirement that is easy to get wrong: **a run needs a start date, and
cohort computation must be scoped by it.** A per-run snapshot row alone does not
help, because the ledger query is what mixes the runs together.

Sketch:
- `preorder.preorder_run (product_id, run_no, run_started_on, run_label, ...)`,
  with `run_no` ascending per product and `run_started_on` as the boundary.
- `lifecycle_snapshot` keyed `(product_id, run_no)` instead of `product_id`.
  Existing rows migrate to `run_no = 1`.
- `compute_presale_commitment_total` additionally scoped
  `occurred_at >= run_started_on`, so a cohort contains only its own run.
- `fetch_snapshot_candidates` tests for a snapshot of the **current** run, not
  of the product.
- `fetch_banked_presales` reads the current run's row, and its ledger fallback
  takes the same run scoping.
- Classification needs no change: a run is open or not by date and inventory as
  it is today.

**Open design questions**, none answered:
- Is a reissue NYT-reportable at all? `vw_reportable_preorders` requires
  `status = 'historical_preorder'` and computes the report week from
  `effective_pub_date`; a reprint of an old edition may not qualify, in which
  case runs after the first want excluding rather than re-reporting.
- What opens run 2 — a person, or the pub date moving forward past a closed
  run? A date edit is the observable event, which argues for deriving it, but
  deriving it would have retroactively opened runs during the Move 1d fold.
- Septime's 12 stale lines turned out to be fulfilled run-1 orders (I2, R3), so
  that question is settled. The live one: when run 2 opens, does the cohort
  boundary need the run start date, the pub date, or both?

**Interaction with rev2 Move 2 — this one is a hard ordering constraint.**
Move 2 strips the date tags. With `effective_pub_date` now carrying the reissue
date, the **original publication date would have no home**: it would survive
only incidentally in `pubdate_history`. For a bookstore that is a real
bibliographic loss. **A field for original publication date has to exist before
Move 2 runs**, whether or not the run model is built.

### Landmine 21: the reconciliation sweep is dead, and reviving it as-is double-counts (found 2026-11-24)

**It has not run since 2026-03-31.** `preorder.reconciliation_log` holds 915
rows, newest `2026-03-31 14:31:40`, **zero in the last 30 days**. Amendment A2
states the nightly sweep is "required, not optional" and "a correctness
requirement for Move 1", precisely because webhook delivery to preorder-service
is lossy (Landmine 13). It has been absent for nearly eight months, which is why
I2's stale lines are still sitting in the ledger.

**Reviving it unchanged would double-count.** On 2026-03-31 the sweep logged
`action: adjusted` **five times** for Septime, each run recomputing
`ledger_open_qty 9, shopify_open_qty 0, delta −9`. It never saw its own
correction, because open quantity is computed over the clean topics only
(`orders/create`, `orders/fulfilled`, `refunds/create`) and the correction is
written as `reconciliation.adjustment`, which that set excludes. Only one
adjustment row survived, and **not because anything forbids a second**: the
unique indexes on `commitment_ledger` cover the four order topics,
`tracking_id`, positive commitments, and `(topic, event_id, line_item_id,
product_id, delta_qty, ...)`. Nothing constrains `reconciliation.adjustment` by
product. The five runs shared an event identity and deduped on the idempotency
index; a fresh run would not.

Estate-wide there are **93 adjustment rows, −154 units, exactly one per
product** — all from that single day. Re-running the sweep today would re-adjust
every one of those 93 products, taking the total to roughly −308.

**Before the sweep is turned back on**, one of these has to be true:
1. open quantity includes `reconciliation.adjustment`, so an adjusted product
   reconciles to zero delta and is left alone; or
2. a unique index constrains the adjustment topic per product, so a second
   write cannot land.

(1) is the real fix; (2) is a backstop that would mask a genuine second
adjustment. Do both, with (1) load-bearing.

**Also noticed, cosmetic:** `commitment_positive_once` and
`ledger_unique_positive_commitment` are byte-identical unique indexes on
`(order_id, line_item_id) where delta_qty > 0`. One is redundant. Harmless, but
it doubles the write cost on the hottest path in the ledger.

### Landmine 22: every fulfillment in the ledger is dated at order-creation time (found 2026-11-24)

**Measured:** 7,830 of 7,830 `orders/fulfilled` ledger rows in the last 120 days
carry an `occurred_at` **identical** to their line's `orders/create` row. Zero
exceptions.

**Mechanism.** `pick_occurred_at` tries candidates in order and for
`orders/fulfilled` the first is the payload's top-level `created_at`. A real
Shopify `orders/fulfilled` webhook **is an order object**, whose top-level
`created_at` is when the ORDER was placed. So the fulfillment's own timestamp,
which sits under `payload.fulfillment.created_at`, is never reached.

**What this corrupts.** `lifecycle_snapshotter.compute_presale_commitment_total`
freezes the presale cohort as the net of `orders/create`, `orders/fulfilled` and
`refunds/create` with `occurred_at` before ET midnight of the pub date. Preorder
fulfillments happen at or after the pub date — that is the whole model — but
being dated at order time they land **inside** the cohort window and cancel
their own creates.

Across 123 closed snapshots: **2,175 creates before the boundary against −2,607
fulfillments before it.** More shipped than ordered inside the window, which is
impossible unless the dating is wrong. 63 of those 123 hold
`presale_commitment_total = 0`, Septime among them despite a real 501-unit run.

This is very probably the true cause of the note left open under R1, that "the 7
historical titles' presale totals are still one short each." It is not one. It
is most of the cohort.

**Blast radius, checked rather than assumed:**

| Surface | Affected? | Why |
|---|---|---|
| `lifecycle_snapshot.presale_commitment_total` | **yes** | the computation above |
| `weekly_release_engine.fetch_banked_presales` | **yes** | prefers the snapshot |
| `vw_reportable_preorders` | **no** | its presale CTE uses `orders/create`, `orders/paid`, `orders/cancelled`, `refunds/create`, `orders/create_backfill` — pointedly **not** `orders/fulfilled` |
| `get_current_preorder_committed_qty` | **no** | no date boundary; sums all history |
| `vw_preorder_products` commitment columns | **no** | same, no boundary |

**NYT reporting quantities are therefore safe.** The damage is confined to the
frozen cohort and what reads it.

**Fix, when it is taken on:** reorder the `orders/fulfilled` candidates in
`pick_occurred_at` so the fulfillment's own timestamp wins —
`payload.fulfillment.created_at`, then `fulfilled_at`, and only then the
top-level `created_at` as a last resort. A test should assert that an order
object with both timestamps resolves to the fulfillment's.

**Fixing it forward does not fix history.** The 7,830 existing rows stay
mis-dated unless recomputed, and `lifecycle_snapshot` is write-once, so
correcting the frozen cohorts is a separate decision — the same one left open
under R1 and R2. Do not rebuild snapshots as a side effect of fixing the dating.

Repair R3's 12 rows are the only correctly-dated fulfillment rows in the table,
because that script supplies no top-level `created_at` on purpose.

### Resolved

#### Landmine 14: multi-line fulfillments under-recorded — RESOLVED 2026-10-17 (PR #41 + repair R2)

**Mechanism.** `_extract_order_facts` wrote one tracking row per line item only
for `orders/create`, `orders/updated` and `orders/cancelled`. Every other topic,
including `orders/fulfilled` and `refunds/create`, produced a single row for the
whole order. The ledger builder derives a row per line, but
`ledger_tracking_unique (tracking_id)` admits one ledger row per tracking row
with `ON CONFLICT DO NOTHING`, so the tracking-row count capped the ledger rows:
on a multi-line order only the first line was recorded.

**Scale, 12 months to 2026-10-16:** 1,433 of 4,822 fulfilled preorder lines
(~1,555 units) never subtracted, roughly 30%, steady month over month. 68 of 72
open lifecycle snapshots could not close, since closure needs commitment <= 0.

**Fix (PR #41):** every order topic now writes one tracking row per line, and
`refunds/create` gained its own branch — refunds nest the original line under
`refund_line_items[].line_item`, and `payload.id` is the REFUND id, so the order
id comes from `order_id`. Verified in production 2026-10-16/17: order #88063
(3 lines) produced 3 tracking rows and 3 ledger rows, netting 0; #88049 and
#88064 likewise. Under the old code #88063 would have recorded one line of three.

**Repair R2, executed 2026-10-17 14:56:41 UTC.**
- 1,450 tracking rows written (1,435 fulfillments, 15 refunds) across 1,039
  orders and 167 titles, rebuilt from `public.webhook_logs` payloads back to
  2026-03-06 (none archived).
- As with R1, the repair writes TRACKING rows and lets the standard builder
  derive the ledger, so one code path stays authoritative and the per-topic
  unique indexes prevent double counting.
- The builder then wrote 1,515 fulfillment rows (−1,601 units) and 17 refund
  rows (−18). More than 1,450 because each repair row's payload also covers its
  sibling lines; the extras were absorbed by the unique indexes.
- Scope was **preorder titles only**: 19,693 lines were missing in total, but
  the other ~18,000 are ordinary retail lines that nothing reads.

**GAP FOUND 2026-11-24 — the R2 backfill is incomplete.** Repair R3 found 4
multi-line fulfillments on Septime (English) dated 2026-03-29 to 2026-05-11,
inside R2's window, where sibling lines of the same order were recorded and
Septime's line was not. R2 should have caught them and did not. The likely
reason is its **selection**: it appears to have looked for fulfillments wholly
absent from the ledger rather than for absent *lines*, so a partially-recorded
multi-line fulfillment looked already done. That is the exact shape of this
landmine, which makes it an easy thing to miss.

Consequences: the ~30% figure above is a floor, not a measurement; more
multi-line residue is expected on other titles; and the full Landmine 19 pass
must select per line, not per fulfillment. `scripts/repair_missing_fulfillments.py`
already does, and R3 is its pilot.

**Find the repair rows** (the marker says 2026-10-16; it was drafted the day
before it ran):

```sql
select * from preorder.tracking where processing_notes like 'repair 2026-10-16:%';
```

**A guard earned its keep.** The dry run counted 1,436 fulfilled lines; by
execution time it was 1,435, because a fulfillment had been correctly recorded
by the new code in between. The frozen-count guard refused the write; it was
replaced with a range check, and the final insert asserts it matches what was
selected.

**Residue:** 64 snapshots remain open for a different reason — see Landmine 19.

The original entry is preserved below.

##### (original) Landmine 14: multi-line fulfillments under-recorded in the commitment ledger (found 2026-09-21)

**Mechanism:**
- For `orders/create`, the webhook handler writes **one tracking row per line
  item**.
- For `orders/fulfilled`, `_extract_order_facts` returns **a single row for
  the whole order**.
- The ledger builder then derives a −row for every fulfilled line from the
  payload.
- But `ledger_tracking_unique (tracking_id)` allows only one ledger row per
  tracking row, and the insert is `ON CONFLICT DO NOTHING`. So **only the
  first line's fulfillment is recorded; the rest are silently dropped.**

**Evidence, last 30 days as of 2026-09-21:**

| Order type | Fulfilled preorder lines | With a −row |
|---|---|---|
| Single-line | 924 | **924** |
| Multi-line (148 orders) | 228 | **80** |

So **146 shipped units were never subtracted** in 30 days alone. Creations are
not affected: 664 of 664 multi-line create lines are recorded.

**Impact:**
- Open commitments are **overstated** for any title sold in multi-line orders.
- Lifecycle snapshots close only when commitment is ≤ 0, so affected titles
  may **never close**.
- Dashboard commitment figures are inflated.

**Unverified:** whether `orders/paid`, `orders/cancelled` and
`refunds/create` share the defect. They take the same single-row path in
`_extract_order_facts`. How far back the defect goes is also unknown.

**Scheduled (owner, 2026-09-22):** after the Landmine 9 unmount and **before**
rev2 Move 0.4. It is the only open item actively corrupting live data, and the
dashboard shows the inflated figures. It starts read-only; any fix or backfill
is proposed for approval first, as the R1 repair was.

**Needs:**
1. A dedicated investigation: the scope by topic and the full history.
2. A fix, either in the handler (one tracking row per line for every order
   topic) or in the builder (key idempotency on the per-topic natural keys
   that already exist, not on `tracking_id`).
3. A backfill of the missed rows from the stored payloads.
4. A decision on recomputing affected lifecycle snapshots.
5. Then complete R1's outstanding order, #80284.

#### Landmine 9: unauthenticated `/approvals` router — RESOLVED 2026-10-16 (unmounted)

`routes/approvals.py` was mounted in `main.py` with no auth dependency. The
only app-wide middleware is CORS, which restricts browsers but not scripts, so
`GET /approvals/list` was world-readable and `POST /approvals/approve` and
`/approvals/revoke` were world-writable — both writing to
`preorder.approvals`, including its `override_pub_date` column.

**Fix: unmounted**, per the owner decision of 2026-09-22, rather than adding
auth to a router nothing calls.
- The `include_router` line and its import are removed from `main.py`, with a
  comment at the call site explaining why.
- `routes/approvals.py` is **kept**, unmounted. The table is untouched and
  `scripts/verify_preorder_schema.py` still expects it.
- Re-confirmed before unmounting: no caller in this repo, none in
  `admin-dashboard`, table dormant (1 row, last touched 2025-11-10).

**Verification:** the OpenAPI schema lists 52 paths and none contains
"approval"; the three endpoints return 404; `/healthz`, webhooks, reclassify
and all `/admin/preorders` routes including `/holds` are still mounted.
`tests/test_approvals_unmounted.py` fails if the router is mounted again, so
whoever does it has to add authentication first. Mutation-checked: remounting
fails 4 of its 5 checks.

Note for anyone introspecting routes: this FastAPI version keeps included
routers as `_IncludedRouter` objects rather than flattening them into
`app.routes`, so `app.routes` carries no usable paths. Use
`app.openapi()["paths"]`.

The original entry is preserved below.

##### (original) Landmine 9: `/approvals` router is mounted with NO authentication

`routes/approvals.py` is included in `main.py` with no auth dependency. The only
app-wide middleware is CORS, which restricts browsers, not scripts or `curl`.

Its endpoints:
- `GET /approvals/list` reads `preorder.vw_pending_approvals`.
- `POST /approvals/approve` **writes** `preorder.approvals`, including an
  `override_pub_date` column.
- `POST /approvals/revoke` **writes** `preorder.approvals`.

Found from code on 2026-09-19. It was deliberately not probed against
production. No callers exist in this repo or in `admin-dashboard`, and the table
is dormant (1 row, last updated 2025-11-10).

**Owner decision, 2026-09-22: unmount the router.** A dedicated PR removes the
`include_router` line from `main.py`. Re-confirm there are still no callers
first, and after deploy check that the routes return 404. It is not part of the
pub-date phase. Its `override_pub_date` column feeds only
`vw_pending_approvals`, not the classifier.

#### The inferred delayed-import hold — REPLACED 2026-10-16 (PRs #37, #38, and the release-queue migration)

Not a landmine, recorded here because it changed classification semantics.

**Was:** the engine inferred a hold from (past pub date AND no inventory
arrival AND inventory <= 0) and kept such titles `active_preorder`
indefinitely. "Political Appetites" sat that way past its pub date with 2
unresolved units, invisible to the No Arrival alert, which only counts
`historical_preorder`.

**Owner decision (2026-10-15):** once a pub date passes and stock has not
arrived, a title is a historical preorder with unresolved commitments. The
only legitimate hold is a deliberate one — a signing, or stock genuinely in
transit — and it needs an end date.

**Now:**
- `preorder.preorder_hold` holds `hold_until`, `reason`, `note`, `created_by`
  (migration `2026_10_create_preorder_hold.sql`).
- `services/hold_service.py` reads and writes it; `routes/admin_holds.py`
  exposes `GET/PUT/DELETE /admin/preorders/holds[/{product_id}]` under
  `X-Admin-Token`, using the lazy Supabase client.
- `classification.engine._is_held` replaced `_is_delayed_import`. It requires
  an active hold and collection membership, and is deliberately NOT
  conditioned on inventory, because an `event` hold usually has stock on hand.
- `anomaly_stale_collection` no longer requires an arrival record; the
  exemption is `has_active_hold`.
- `services/cleanup_guard.py` reads the hold record instead of inferring one;
  the cleanup routes refuse a held title with 409 and accept `?force=true`.
- `vw_preorder_products` and `vw_preorder_release_queue` expose `hold_until`,
  `hold_reason`, `hold_note`, `hold_active`.

**Evidence:** a shadow diff ran the old and new engines over all 28
in-collection titles — the only ones whose path can change, since both altered
branches require collection membership — with **zero status changes**. Post-
deploy, 41 webhook deliveries succeeded with no failures and six titles
reclassified normally.

**Why `hold_active` is server-side:** see Landmine 18. The dashboard and the
backend must not each compute expiry.

#### Landmine 12: `InventoryItem.variant` deprecation — RESOLVED 2026-09-22 (PR #29)

**Fix.** `shopify_service.INVENTORY_ITEM_TO_PRODUCT_QUERY` now reads the
`InventoryItem.variants` connection. `_product_gids_from_inventory_item`
collects the distinct products across the returned variants (`nodes` or
`edges`) and **refuses to guess** if an item ever maps to more than one
product, rather than risk crediting stock to the wrong title.

**Pre-merge smoke run** (owner, 2026-09-21, production credentials, 2026-07):
- `shopify_service.py::InventoryItemToProduct` **OK**, served `2026-07`.
- The `InventoryItem.variant` deprecation header is **gone**.
- `Publication.name` is the only remaining deprecation (Landmine 15).

**Live verification (2026-09-22, ~20 hours after deploy).** Of the webhooks
delivered since the merge at 2026-09-21 21:23 UTC:
- **50 `inventory_levels/update` events, all delivered successfully**, and 173
  deliveries of all topics with zero failures.
- Of the 29 events whose inventory item is present in `inventory_item_map`,
  **all 29** products were reclassified within seconds of delivery; none was
  missed.
- The other 21 events reference items missing from that stale map
  (Landmine 17), so they cannot be joined directly. Most show a
  classification in the same window. The few that do not are explained by
  `last_classified_at` being overwritten by a later classification of the same
  product — for example inventory item `43643788263557`, whose most recent
  event resolved to "Eat (Like) the Rich".

A resolution failure would log `Reclassification failed` and leave the product
unclassified. No such gap was found.

The original entry is preserved below.

##### (original) Landmine 12: `InventoryItem.variant` is deprecated (inventory-webhook path)

`shopify_service.INVENTORY_ITEM_TO_PRODUCT_QUERY` uses
`inventoryItem { variant { product { id } } }`. This query maps inventory
webhooks to products and feeds arrival records.

Shopify deprecated `InventoryItem.variant` in **2026-01** in favor of the
`InventoryItem.variants` connection. `variant` still works in all supported
versions, including `2026-07`, but will be removed in a future version.

**Ordering constraint:** the `variants` connection does **not** exist before
`2026-01`. The migration must ship only **after** production is confirmed
serving `2026-07`. Shipping it earlier would break inventory webhooks while
Railway still pins `2025-10`.

**Now unblocked (2026-09-21):** production serves `2026-07` (Landmine 3
resolved). The smoke run showed this deprecation header at `2026-07` only, as
predicted.

**Needs:** the migration PR. Rerun the smoke script before merge; the header
should disappear.

#### Landmine 5: stub classifier in `classification/types.py` — RESOLVED 2026-09-22 (PR #30, rev2 Move 0.3)

The pasted "contract-only skeleton" of `classify_preorder_product` (17 lines,
returning `anomaly_missing_tag` for every product) is deleted. `types.py` now
holds only `ClassificationInput` and `ClassificationResult`.

Verified before removal: all 13 importers of `classify_preorder_product` take
it from `classification.engine`; both dataclasses are defined once, in
`types.py`, and `engine.py` imports them from there; there are no wildcard
imports.

`tests/test_classification_types.py` guards it: the types module defines no
functions, exposes no classifier, and `engine` re-exports the same class
objects rather than copies. Restoring the stub fails the guard.

The original entry is preserved below.

##### (original) Landmine 5: stub classifier in `classification/types.py`

The file defines a second `classify_preorder_product` that returns a placeholder
`anomaly_missing_tag`. Nothing imports it today. Importing the wrong one would
silently misclassify everything. **Needs:** deletion, scheduled as rev2 Move 0.3.

#### Landmine 3: pinned Shopify API version — RESOLVED 2026-09-21 (PR #27 + Railway change)

**Code: PR #27.**
- `shopify_version.get_api_version()` is the single source of truth, with a
  default of `2026-07`.
- A drift-guard test fails on any version literal outside it.
- `scripts/smoke_shopify_api_version.py` is a read-only, differential check.

**Smoke test.** Run by the owner on 2026-09-21 with production credentials,
baseline `2025-10`, target `2026-07`:
- **15 of 15** production read operations OK on both versions.
- 0 regressions, 0 pre-existing errors, 0 served-version mismatches.
- Deprecation headers:
  - `InventoryItem.variant` at `2026-07` only (Landmine 12).
  - `Publication.name` on both versions (Landmine 15).
- `marketDrivenShipping=False` (Landmine 11).
- Verdict: **SAFE TO BUMP**.

**Railway change.** `SHOPIFY_API_VERSION=2026-07` was set, and the service
redeployed at **2026-09-21 20:56:37 UTC**. The local `.env` was updated too.

**Post-deploy evidence:**
- The `order_tagger` job at 21:03 UTC called `admin/api/2026-07/graphql.json`:
  5 requests, all `200`, 0 errors.
- The `lifecycle_snapshotter` (21:01, 21:05) and `commitment_ledger` (21:05)
  jobs returned `ok: true`.
- The web service accepted and processed a webhook after the redeploy: an
  `orders/paid` delivered successfully, with its tracking row written.
- There have been no failed deliveries to preorder-service since 2026-09-11.

**Still open, split out:** the org-wide sweep of other repos is now
Landmine 16.

The original entry is preserved below.

##### (original) Landmine 3: pinned Shopify API version is about to become inaccessible

`2025-10` is accessible until **2026-10-16 15:00 UTC**. After that, Shopify
serves requests with the oldest accessible stable version. The latest stable
version is `2026-07`.

**Code side done (rev2 Move 0.2 PR):**
- All six call sites now go through `shopify_version.get_api_version()`. There
  had been three different defaults: `2025-10`, `2025-01`, and the legacy
  `API_VERSION` name.
- The code default is now `2026-07`.
- A test guards against drift.
- `scripts/smoke_shopify_api_version.py` provides a read-only differential check.

**Same deadline, other repos.** This is a separate org-wide sweep, not part of
the pub-date phase. Status below is owner-confirmed on 2026-09-19.

**Live**, so check each repo's Shopify usage and version setting:
- `webhook-gateway`
- `admin-dashboard`
- `supply-chain-service`
- `damaged-books-service` (code default `2025-10`)
- `sr-ops-suite` (code default `2025-10`; its `docs/SHOPIFY_API_VERSIONING.md`
  lists a worker and the admin-dashboard backend)
- `request-service` (code default `2024-10`)
- `door-list`
- `edelweiss-service`
- `backorder-service`

Code defaults matter only where the env var is unset. The org code search
matched the literal `admin/api`, so repos that build URLs differently were not
covered. The sweep needs its own inventory.

**Dead or dormant**, so ignore:
- `NYT_weekly_and_preorder_release`
- `preorder-slack-status`
- `setwise_inventory_manager`
- `shopify-reports`
- `used-books-automation`
- `ISBNFinder`
- `preorder-dashboard`
- `sandbox`
- `shopify-packingslip-enhancements`
- `events-directory`
- `kal-shipping`
- `weekly-nytimes-poaudit-reporting`
- `request-mgmt`
- `my-test-app`

**Still open — this is what actually moves production:** set
`SHOPIFY_API_VERSION=2026-07` on **every** Railway service that has it, after
the smoke script passes. The GitHub workflow's `API_VERSION` secret is covered
by Landmine 1. Resolve this landmine only once production is confirmed serving
`2026-07`.

#### Landmine 8: test suite baseline is red — RESOLVED in PR #25 (rev2 Move 0.1)

The suite went from 146 passed / 16 failed / 1 error to **178 passed / 1 skipped**.

What PR #25 fixed:
- **Shared test fake.** It added the shared in-memory `tests/fakes.py`
  (`FakeSupabase`) that mirrors `.schema().table()`. Tests now assert DB state.
- **Snapshotter fake.** It rewrote the lifecycle-snapshotter fake to model the
  current queries.
- **Stale test.** It replaced the stale delayed-import test.
- **Dead-code test.** It skipped the dead override-service test with a reason
  (Landmine 6).
- **Dependencies.** It added `requirements-dev.txt`.
- **Two silent traps:**
  - `.gitignore` excluded all of `tests/`, so new test files were never
    committed.
  - `tests/test_inventory_arrival_replay.py` had a trailing space in its name,
    so pytest never collected it.
- **Diagnosis of the 5 previously undiagnosed failures:**
  - The 4 lifecycle-snapshotter failures were fake drift. One of those tests
    also asserted behavior production had removed.
  - The override-service failure was call-style drift on dead code.

The original entry is preserved below.

##### (original) Landmine 8: test suite baseline is red

A local run at `6677400` gave 146 passed, 16 failed, 1 collection error.

- At least 10 failures are fake Supabase clients that lack `.schema()`
  (orchestrator, persistence, `test_pubdate_history`).
- 1 failure is a stale test, `test_no_future_date_blocks_active`, which asserts
  pre-delayed-import behavior.
- 5 failures are undiagnosed: lifecycle-snapshotter (4) and override-service (1).
- `test_reclassify_endpoint.py` needs live Supabase env to import.
- `pytest` and `pytest-asyncio` are not in `requirements.txt`.

**Needs:** rev2 Move 0.1, before any orchestrator change.

---

## Correct references (verified accurate — safe to trust)

For contrast, these correctly describe the current auth and were confirmed
during the audit:

- `shopify_token.py` — the source of truth for auth.
- `shopify_client.py` — "this client never reads SHOPIFY_ACCESS_TOKEN."
- `jobs/order_tagger.py` — "no longer reads SHOPIFY_ACCESS_TOKEN."
- `docs/shipping_profiles.md` Auth section.

---

## How to use / extend this file

- Before trusting a doc, find its row. If it says **Not yet re-verified**, read
  the relevant code instead, then optionally upgrade the row with a real status
  and any errata.
- Record errata here rather than editing them into a large handoff inline —
  patching one paragraph of a big file means rewriting the whole file, which is
  the truncated-write hazard. Small, additive status notes here are safer.
- When you fix a landmine, move its entry to a "Resolved" note with the commit/PR
  rather than deleting it, so the history of the trap is preserved.
