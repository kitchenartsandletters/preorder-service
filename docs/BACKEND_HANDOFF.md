# preorder-service — backend handoff

Orientation for anyone — person or assistant — picking up backend work on this
service. A **pointer document**: it records conventions that are expensive to
rediscover and sends you elsewhere for substance. It deliberately does not
duplicate `docs/DOCS_STATUS.md`, which is the registry.

First written 2026-11-30 to seed a fresh backend chat. **This file is
canonical**; the copy in the claude.ai Project is a pointer to it. Update this
one.

## Read these first, in this order

1. **`docs/DOCS_STATUS.md`**. The
   registry of everything known to be wrong, fixed, or contracted. Numbered
   landmines, cross-service contracts (C1–C3), incidents (I1, I2), repairs
   (R1, R2, R3). Every entry says what was measured and when. **Trust it over
   any other doc in the repo**, and over anything in this file.
2. **`CLAUDE.md`** in the repo root. Branch and deploy conventions.
3. **"KAL Infrastructure — Credential & Service Status"**, a doc in this
   Project. Estate-wide credential state. **Do not reproduce its contents into
   chat** — it is an index of which credential lives in which service, and it
   includes literal secret values. Read it when you need it; cite it by name.

## The service

Python 3.13 / FastAPI. `main` is live; Railway auto-deploys on merge, and the
branch Railway builds is configured in Railway, not the repo. Supabase schema
`preorder` on project `evzradwmnzcuwzckgtmv` (named "webhook-gateway"). Shopify
Admin GraphQL, version resolved only through `shopify_version.get_api_version()`
— never hard-code one; a test enforces it. Admin routes authenticate with
`X-Admin-Token`.

Classification is the core: `classification/engine.py` assigns each product a
status (`active_preorder`, `early_stock_arrival`, `historical_preorder`,
`anomaly_*`, `not_a_preorder_product`) which everything else reads. Commitment
is a ledger derived from `preorder.tracking` by a 5-minute cron
(`build_commitment_ledger.py`), and its per-topic unique indexes are what make
double counting impossible — that property is load-bearing in every repair.

## Working conventions

These were arrived at the hard way. Changing them is fine; doing so by accident
is not.

**Delivery.** Work is delivered as `git format-patch` patches sent as files. The
owner applies them with `git am` and pushes under their own credentials. Do
**not** use GitHub MCP `push_files` for multi-file changes: it requires
transcribing whole files and produced two real corruption errors (a comment
divider and an escaped emoji) that were only caught by byte-comparing the
pushed tree.

A stop hook complains that branches have unpushed commits. Under this workflow
that is expected and correct — the commit is the patch's source and lands under
the owner's credentials. Say so briefly and move on; do not push.

**Migrations.** Applied directly via the Supabase MCP tool, with the `.sql` file
committed afterwards as the record. Mark such commits `(APPLIED)` in the subject
so nobody re-applies them. Views are replaced, never altered, so **append new
columns at the end** — `admin-dashboard` consumes `vw_run_state` positionally
and `vw_preorder_products` by name.

**Tests.** Plain `pytest`, fully offline: `tests/conftest.py` supplies
placeholder env and `tests/fakes.py` provides `FakeSupabase`, which mirrors the
production `.schema(...).table(...)` chains and has `from_()` as an alias. Use
it rather than `MagicMock`.

Two practices that have repeatedly earned their keep:

- **Mutation-test every new guard.** Break the thing the guard protects and
  confirm a test fails, then restore. Several guards looked right and caught
  nothing until this was done.
- **Verify a payload against its real consumer, not your model of it.** The R3
  repair's central test runs the actual ledger builder over the synthesized
  payload. That is how we learned `pick_occurred_at` prefers a top-level
  `created_at`, which would have mis-dated every repaired fulfillment.

**Operator scripts.** Dry run by default, `--apply` to write. Load `.env` with
`load_dotenv(REPO / ".env")` *inside* `main()`, not at import, so importing the
module in tests has no side effect. `scripts/` is excluded from the
smoke-coverage guard in `tests/test_smoke_shopify_api_version.py`, so a script
needs no `SOURCE_FILES` entry.

**Repairs.** Write `preorder.tracking` rows and let the standard builder derive
the ledger. Never write `commitment_ledger` directly — that bypasses the unique
indexes that prevent double counting. Dry run, show the owner the plan, get
approval, then `--apply`. Use range guards, not frozen counts: R2's frozen count
wrongly refused a correct write because a legitimate fulfillment landed between
the dry run and the apply.

**This Project's synced knowledge lags `main`.** A RAG hit once showed a
four-topic `compute_presale_commitment_total` that would have made a docs entry
wrong; the live code had three. Check any RAG result against the repo before
acting on it.

## Live right now — two dated items

Two out-of-print titles are being reissued, same Shopify product and same ISBN
as their original runs, which the lifecycle model cannot represent (Landmine
20). Both are selling.

| Title | Product ID | Ships | Owed | Hold until |
|---|---|---|---|---|
| A Very Serious Cookbook: Contra Wildair | 5238867361925 | **2026-12-07** | ~94 | 2027-01-06 |
| Septime (English) | 6598890029189 | **2026-12-16** | ~19 | 2027-01-15 |

**Standing instruction: do not queue Septime for release.** Its run-1
`lifecycle_snapshot` is closed with `presale_commitment_total = 0`, and
`weekly_release_engine.fetch_banked_presales` prefers the snapshot — so the
reissue would release as though it had no presale cohort.

The `awaiting_stock` holds exist so that `jobs/pub_date_transition.py` does not
reclassify either title to `anomaly_stale_collection` when its pub date passes
with stock not yet arrived. **The holds expire.** If a reprint slips past the
dates above, the anomaly returns — that is the mechanism working, not a bug.

## Open work, roughly in the order I would take it

0. **Market-driven shipping (top priority, set by the owner 2026-12-07)** —
   move the shipping-profile system off merchant delivery profiles before
   2027-07-01. Shopify's merchant rollout began 2026-10-01, so a manual opt-in
   would break us today; nobody opts the shop in. Plan and audit:
   `docs/market_driven_shipping.md`. Tracking: kal-ops PRE-007 (#19) and its
   sub-issues.
1. **Landmine 22** — every fulfillment in the ledger is dated at order-creation
   time (7,830 of 7,830 rows). Reorder the `orders/fulfilled` candidates in
   `pick_occurred_at` so the fulfillment's own timestamp wins. A few lines plus a
   test, and it stops the frozen cohort being corrupted for every future title.
   Recomputing the 7,830 historical rows and the write-once snapshots built from
   them is a **separate** decision; keep them apart.
2. **Landmine 21** — the reconciliation sweep has not run since 2026-03-31,
   which amendment A2 calls a correctness requirement. It cannot be revived
   as-is: open quantity is computed over the clean topics only, which excludes
   the `reconciliation.adjustment` rows the sweep itself writes, so it would
   re-adjust all 93 already-adjusted products.
3. **Move 1g remaining gates** — `scripts/delete_override_metafield.py` dry run
   then `--apply`; the frontend drops `override_status`; then apply
   `db/migrations/2026_10_move1g_retire_override.sql`, which drops
   `preorder.product_overrides`.
4. **Landmine 19 residue** — ~500 units of pre-log commitment, 64 open
   snapshots, plus Septime's 4 orphan fulfillments and order #80284. Use
   `scripts/verify_open_commitment_lines.py` (read-only) and
   `scripts/repair_missing_fulfillments.py` (dry run by default). **Select per
   line, not per fulfillment** — that is how R2 missed four lines inside its own
   window.
5. **`preorder.tracking` retention** — 621 MB of PII, paused on counsel. The
   same decision should cover exports taken from live data, which KAL has no
   home or retention rule for.
6. **Roadmap** — Move 0.4 (shared input builder, Landmine 4), then Moves 3 and 2
   (tag simplification, date-tag strip). **Move 2 has a hard precondition**: it
   strips the date tags, and with `effective_pub_date` now carrying a reissue's
   availability date, the original publication date would have no home. A field
   for it must exist first. `preorder_run.edition_pub_date` partly covers this.

## The estate

Sibling services, each with its own chat. The owner relays between them.
**Convention: finish the work here before drafting an update for another chat**,
and give them something paste-ready.

- **admin-dashboard** (frontend + backend) — renders preorder data read-only; it
  does not recompute preorder logic. Consumes `GET /admin/preorders/run-state`.
- **webhook-gateway** — delivers Shopify webhooks here. Lossy historically:
  Landmine 13 records 22,890 events lost 2026-04-27 to 2026-09-11, none
  replayed. Much of Landmine 19 traces back to this.
- **edelweiss-service** — scrapes Edelweiss, writes
  `preorder.pubdate_discrepancies` and `public.ew_title_cache` into *our*
  project. See contract C3.
- **supply-chain-service** — backorder tracking. See contract C1.

**Three cross-service interfaces you can break silently:**

- `vw_run_state.has_prior_closed_run` and `.current_run_edition_pub_date` —
  edelweiss-service's verifier reads both. Renaming either, or changing its
  meaning, breaks it.
- `preorder.product_status.status` — supply-chain-service keys backorder
  decisions on the classification values. C1 explains why the `preorder` tag
  must not be used for this and must not be bulk-removed.
- `vw_preorder_products.inventory` is `GREATEST(x, 0)` and can never show
  oversell. Consumers needing real inventory use
  `vw_run_state.inventory_unclamped`. Recorded as C2.

**An edition-date mismatch in edelweiss-service's digest is fixed on our side**,
in `preorder_run.edition_pub_date`. Their digest repeats daily until it is.

## Two habits worth keeping

Record findings in `docs/DOCS_STATUS.md` as you go, batched with the code
change that produced them, and correct entries that have gone stale rather than
leaving them — several entries in it were written by someone who then found
their own earlier claim wrong within the hour, and saying so explicitly is what
makes the document worth trusting.

And measure before recommending. Nearly every good decision in this history came
from a query someone ran rather than an inference someone drew: the heuristic
for detecting reissues was rejected because five date jumps were examined and
three were bookkeeping; the `preorder` tag was kept because 188 reportable rows
and 80 open snapshots were counted first.
