# Market-driven shipping: migration plan for shipping profiles

**Status: done (2026-12-07).** Option A built (PRE-025), verified on the
preview dev store (PRE-026, pass), and Shopify's compatibility
self-attestation submitted by the owner for "Market-driven shipping" via the
"app-owned delivery profile" path. Shopify can now move the shop when it is
ready; a manual opt-in is no longer a breakage risk. Split shipping and
ship-and-pickup were not attested. Tracking: kal-ops
`PRE-007` (#19) and its sub-issues. Written 2026-12-07 against `main` `3740f39`.

Shopify is moving merchant shipping configuration out of delivery profiles and
into Markets ("market-driven shipping", MDS). Our week-based shipping-profile
system (`docs/shipping_profiles.md`) is built on the delivery-profile API, so
it has to be checked and, where it touches merchant profiles, moved before the
shop is switched over.

## Dates (Shopify calls them targets that may shift)

| Date | What happens | Where we are |
|---|---|---|
| July 2026 | Feature preview on new dev stores | Available now |
| **2026-10-01** | Merchant rollout began. New installs of an app not marked compatible see a warning; existing merchants can opt in by hand | **Already passed.** Shopify will not move this shop automatically until our app is confirmed compatible, but a **manual opt-in breaks us** |
| **2027-07-01** | MDS on for all shops; merchant-owned delivery-profile APIs deprecated | Hard deadline |

**Standing rule until the migration ships: nobody opts the shop into
market-driven shipping in Shopify admin.** The smoke script reports
`shop.features.marketDrivenShipping` (last seen `false`, 2026-09-22).

## What breaks on an MDS shop

From Shopify's changelog for API 2026-07 ("Merchant-owned delivery profile
APIs are deprecated for market-driven shipping"):

- Reads of **merchant-owned** profiles (`deliveryProfile`, `deliveryProfiles`,
  location groups) may return a **stale snapshot**. Their zones and rates no
  longer affect checkout.
- Writes to **merchant-owned** profiles (`deliveryProfileCreate`/`Update`/
  `Remove`) may **succeed with no error and change nothing**. No webhook fires.
- **App-owned** profiles are unaffected and keep working through the same API.
- Shopify's test: anything that targets a profile **not created by your app**
  is a merchant-profile interaction.

So a silent failure is the main risk: titles we think we moved, and checkout
rates we think we set, would quietly stop being true.

## Audit: every delivery-profile operation (2026-12-07)

All of them live in `services/shipping_profiles.py`, plus one diagnostic query
in the smoke script. `admin-dashboard` has **no** delivery-profile GraphQL: its
Shipping Profiles screen only calls this service's
`/admin/preorders/shipping/profiles` endpoints. `edelweiss-service` has none.
No code calls `deliveryProfileRemove`.

| # | Operation (GraphQL name) | Function | Called from | Profile it targets | Class |
|---|---|---|---|---|---|
| 1 | `deliveryProfiles` (`ListDeliveryProfiles`) | `list_shipping_profiles` | `GET /shipping/profiles`, reconcile, week-plan, week resolver step 2 (adopt by name), legacy per-date resolver | **Every** profile, including General (default) and any hand-made ones | **Merchant read** (mixed) |
| 2 | `deliveryProfile` (`DeliveryProfileDetail`) | `get_profile_detail` | week resolver step 1 (mapping check), `GET /shipping/profiles/{id}` | Mapped week profile, or any id passed in | App if the profile is ours; **merchant** otherwise |
| 3 | `deliveryProfile` (`ReferenceProfileStructure`) | `_fetch_reference_zone_methods` | every create, `reference-preview`, week-apply preflight | `SHIPPING_REFERENCE_PROFILE_GID`, documented as "such as General" | **Merchant read.** The riskiest read: on an MDS shop it can clone a stale snapshot into every new profile |
| 4 | `deliveryProfileCreate` | `create_profile_from_template` | week resolver step 3, legacy per-date create, `create-direct` | A new profile made by this app | **App-owned** (presumed; see "Open questions") |
| 5 | `deliveryProfileUpdate` `variantsToAssociate` | `assign_product_to_profile` | week-apply, week-assign, legacy `assign` | Week profile, or a legacy per-date profile | App if the profile is ours; **merchant** otherwise |
| 6 | `deliveryProfileUpdate` `variantsToDissociate` | `remove_product_from_profile` | `POST /shipping/profiles/remove/{id}` | The title's current profile. Relies on the title "falling back to General" | App if ours; the fallback itself is merchant config |
| 7 | `deliveryProfileUpdate` `name` | `rename_profile` | `POST /shipping/profiles/{id}/rename`; legacy resolver "repurpose an empty past-dated profile" | Any id passed in; repurpose picks **any** empty past-dated profile | **Merchant write** when the target was made by hand |
| 8 | `deliveryProfiles(first: 5) { nodes { id default } }` | smoke script | manual diagnostics | Any | Merchant read, diagnostic only, harmless |

Week resolver step 2 ("adopt an existing, unmapped profile named for the week,
for example made by hand") is the main path by which a **merchant-owned**
profile can enter the week mapping and then be written to by operations 5–7.

### Which profiles are likely app-owned

- The OAuth client-credentials app (`shopify_token.py`) replaced the legacy
  access token on 2026-06-17. The create path (`deliveryProfileCreate`) first
  appeared on 2026-07-21. So **every profile this service has created was
  created by the current Dev Dashboard app**, as long as its client ID has not
  changed since. Those should be app-owned.
- **General** is the merchant's default profile: merchant-owned.
- Legacy per-date profiles ("October 21, 2026") made **by hand** before
  2026-07-21, and any week profile adopted by name, are merchant-owned.
- The reference profile is merchant-owned if it is General.

This is inference, not verification. One forum report says profiles made with
`deliveryProfileCreate` stayed editable in Shopify admin, which makes their
ownership less obvious. Phase 0 settles it with one read.

## How to verify ownership (read-only)

`deliveryProfiles(merchantOwnedOnly: true)` returns only profiles the merchant
created and excludes profiles an app manages (available on our pinned
`2026-07`). Compare it against the unfiltered list: anything in the full list
but not in the filtered one is app-owned.

```graphql
query OwnershipProbe {
  merchant: deliveryProfiles(first: 100, merchantOwnedOnly: true) { nodes { id name default } }
  all: deliveryProfiles(first: 100) { nodes { id name default coversAllItems } }
  shop { features { marketDrivenShipping } }
  currentAppInstallation { accessScopes { handle } }
}
```

`scripts/probe_mds_ownership.py` runs exactly this, read-only, and prints a
table (owner, default, variant count, `coversAllItems`, GID, name) plus the MDS
flag, the app's scopes and the owner of `SHIPPING_REFERENCE_PROFILE_GID`. It
needs `SHOP_URL`, `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET`:

```bash
# production, with Railway's env
railway run python scripts/probe_mds_ownership.py
# the MDS preview dev store: same app credentials, different store
railway run -- env SHOP_URL=<dev-store>.myshopify.com python scripts/probe_mds_ownership.py
```

Record the result (profile GID, name, owner, whether it holds titles) in this
doc. Profile GIDs and names are fine to record; nothing else from the shop.

## Probe results (2026-12-07)

Run by the owner with `scripts/probe_mds_ownership.py`. "App-owned" means not
merchant-owned; Shopify does not say which app, so profiles from other apps
appear there too.

**Production store** (`marketDrivenShipping=False`): 58 profiles, 23
merchant-owned, 35 app-owned.

| Group | Owner | Count | Holding titles |
|---|---|---|---|
| Week profiles ("Week of …") | app (this service) | 24 | 6, one title each |
| Per-date profiles this service created (IDs 8458…–8462…, e.g. "October 21, 2026") | app (this service) | 7 | none |
| Profiles from other apps (Printful ×2, Printify, "Economy-Standard: Monster Digital") | app (other apps) | 4 | yes, their own products |
| General (default) | merchant | 1 | the rest of the catalog |
| Hand-made per-date profiles ("August 1, 2026" … "November 3, 2026") | merchant | 17 | none |
| Hand-made special profiles ("Non-Media Mail Items", "Citymeals", "Danyaki Apron", "Disfrutar Vol 3", "El Celler de Can Roca: Menu Degustacion 2021") | merchant | 5 | 14 variants in all |

What it settles:
- **The week profiles are app-owned**, so they keep working on an MDS shop.
  Option A stands.
- **No preorder title sits on a merchant-owned per-date profile.** All 17
  hand-made per-date profiles are empty, so phase 4's "move remaining titles"
  has nothing to move today. The empty profiles (merchant and app) can be
  deleted at leisure.
- **The reference profile is General** (merchant-owned): production's
  `SHIPPING_REFERENCE_PROFILE_GID` is `gid://shopify/DeliveryProfile/47916089477`
  (owner, 2026-12-07). So every new week profile clones its carrier methods
  from a merchant profile, and on an MDS shop that read may be stale.
  PRE-025 step 2 is **required**: point the reference at an app-owned profile.
- **Outside this service:** the 5 hand-made special profiles are the owner's
  own shipping config, which Shopify turns into market rates on the switch.
  The other apps' profiles are those apps' responsibility. Neither is touched
  by this service.

**Dev store** `kal-dev-tx0rl39f` (`marketDrivenShipping=True`): only General
(merchant, 26 variants).

**Scopes** (same app on both stores): `read_shipping`, `write_shipping`,
`read_markets`, `read_product_listings` present; `write_markets` absent.
Option A needs nothing new; `read_markets` lets tests read market rates.

## Access scopes

Scopes are configured on the app in the Shopify Dev Dashboard, not in this repo,
and was read by the probe on 2026-12-07 (results above).

| Path | Scopes needed | Have it? |
|---|---|---|
| Today's delivery-profile reads and writes | `read_shipping`, `write_shipping` | Yes, implied by the live create path |
| **Option A** (recommended, below) | No new scopes | — |
| Detect MDS (`shop.features.marketDrivenShipping`) | none beyond today's | Yes, the smoke script already reads it |
| Read market rates (`Market.delivery`) for testing or comparison | `read_markets` | Yes (probe, 2026-12-07) |
| Option B writes (`marketCreate`/`marketUpdate`) | `read_markets`, `write_markets` | Not needed for Option A |
| Contextual Product Feeds (reader Option A) | `read_product_listings`, and the app must be a sales channel | Not needed |

## Recommended path: Option A, an app-owned profile integration

We are a **writer** (we assign titles to profiles) and a **reader** (we list
profiles to reconcile). Shopify's recommended writer path is to manage only
profiles the app created. Our week profiles already work that way when this
service created them, so the work is mostly to **stop touching anything we did
not create**:

1. **Own every profile we write to.** Never adopt a hand-made profile by name;
   create our own instead. Retire the legacy per-date endpoints (`assign`,
   `by-date`, `create-direct`) and the "repurpose an empty past-dated profile"
   step, because they can rename or assign into merchant profiles.
2. **Stop cloning carrier config from a merchant profile.** Today every new
   profile copies its US and World carrier methods from
   `SHIPPING_REFERENCE_PROFILE_GID`. Options: point it at one of **our**
   profiles (a week profile known to be good, or a dedicated app-owned
   "template" profile with no products), or store the method inputs in config
   and validate them against a live app-owned profile. Either way the source
   must be app-owned.
3. **List only what matters.** Reconcile and the week plan should read our
   own profiles. Use `merchantOwnedOnly` to label the rest instead of trusting
   their contents, and treat a title that sits on no app profile as "on
   General", without reading General.
4. **Guard writes on an MDS shop.** Before any write, check
   `shop.features.marketDrivenShipping`; if it is true, refuse writes to any
   profile not known to be ours, with a clear error, instead of letting them
   succeed silently.
5. **Move remaining titles.** Any title still on a merchant-owned profile
   (legacy per-date or adopted) is moved to an app-owned week profile with the
   existing week-apply path.
6. **Do not use `coversAllItems`.** It applies a profile's rates to every item
   in the shop and overrides per-product assignment. Our model is per-title
   assignment, so the flag is wrong for us.

### What was built (PRE-025, 2026-12-07)

| Step | Done how |
|---|---|
| 1. Own every profile we write to | `services/profile_ownership.py`: `assert_writable` refuses any assign, remove or rename on a merchant-owned profile (409), always, not only on MDS. The resolver never adopts a hand-made profile and prunes a mapping to one. Legacy per-date endpoints and resolver removed |
| 2. App-owned carrier source | `scripts/create_carrier_template.py` makes "Preorder carrier template (do not delete)", an empty app-owned profile cloned from General. A merchant reference warns before MDS and is refused on MDS |
| 3. Label what we read | `list_shipping_profiles` adds `owner` and `is_preorder_profile`; week-plan and reconcile match only app-owned profiles by name; `remove` only touches our own profiles |
| 4. Guard writes on MDS | Covered by step 1, which is stricter: merchant writes are refused on every shop |
| 5. Move remaining titles | Nothing to move (probe, 2026-12-07) |

**Production rollout, in order:**
1. Before or right after deploy: `python scripts/create_carrier_template.py`
   (dry run), then `--apply`, against production. It clones from General
   while the shop is still on legacy shipping.
2. Set `SHIPPING_REFERENCE_PROFILE_GID` in Railway to the printed GID.
3. `GET /shipping/profiles/reference-preview` should show
   `reference_owner: "app"`.

## Testing on the dev store (PRE-026)

Step-by-step version for the owner: `docs/mds_devstore_runbook.md`.

Everything runs from a terminal except the checkout itself, so the Markets
settings screens are not needed unless the test fails.

1. In the dev store admin: note the numeric IDs (the number at the end of the
   product page's URL) of two products to act as preorder titles A and B, and
   one in-stock product. All three need a weight and must be on the Online
   Store sales channel.
2. Terminal, with the app credentials exported and
   `SHOP_URL=kal-dev-tx0rl39f.myshopify.com`:
   ```bash
   python scripts/create_carrier_template.py --from-available-carriers           # dry run
   python scripts/create_carrier_template.py --from-available-carriers --apply
   export SHIPPING_REFERENCE_PROFILE_GID=<printed gid>
   python scripts/mds_devstore_check.py --product-a <A> --product-b <B> --pub-date 2027-01-20
   ```
   The template step builds carrier methods from the store's own carrier
   services, because the dev store has no app-owned profile to clone yet, and
   on an MDS shop General can't be trusted. Both scripts pick up the store's
   only location by themselves (otherwise set `SHIPPING_LOCATION_GID`).
   The check script refuses to run on a store that is not on market-driven
   shipping, so it can't touch production, and it never touches Supabase.
3. On the storefront (Online Store → View, with the dev store's storefront
   password), try three US carts and note each shipping option and price:
   A + in-stock, in-stock alone, A alone. The script prints the pass rule:
   each option for A + in-stock should cost about the other two added together
   (decision PRE-023, "keep today's charge").
4. If A alone also shows the store's own market rates, or the mixed cart costs
   the same as in-stock alone, the test failed: record the prices on PRE-026
   and we work out how to keep preorder titles out of the market rates.

### Status (2026-12-07)

- The MDS preview dev store exists (owner, 2026-12-07), the app is installed on
  it, and carrier rates (USPS, UPS, DHL) are set for its US and international
  markets. Tracked in PRE-024.
- Owner confirmed today's checkout behavior: a preorder in a domestic cart adds
  its own carrier shipping on top of the in-stock title's. International carts
  can't mix a preorder with anything else (intl-solo, `docs/intl_solo.md`), so
  the mixed-cart question is domestic only.
- **Decision (owner, 2026-12-07, PRE-023): keep today's charge.** A preorder
  in a domestic cart adds its own carrier-calculated shipping on top of the
  in-stock title's. That is the pass/fail target for the dev-store test.

### Caveats to test before relying on Option A

- **Do preorder titles also get the merchant's market rates?** Shopify says
  products in an app profile "can also be included in a merchant's market
  rates, so the same products may receive rates from both". Today a title on a
  week profile is priced and shipped separately from in-stock items (that is
  the point of the profiles, see `docs/intl_solo.md` "Why"). After the move,
  checkout might show the market rates too, or combine them: Shopify staff on
  the developer forum said carrier rates "will always add together for now".
  What checkout must show for a cart with a preorder and an in-stock title is
  an **owner decision**, and the dev-store test has to show it.
- **Merchants can no longer edit app rates.** After the move, the week
  profiles' rates can only be enabled or disabled in Shopify admin. Any rate
  change goes through this service (the reference or template, then the
  profiles).
- **Carrier-calculated rates at our own location.** Shopify warns that
  Option A does not fit apps that quote carrier rates for the merchant's
  products from the merchant's locations, because before the move the
  merchant's rates win at a shared location. That warning is about
  `coversAllItems` profiles, which we won't use: today each title sits on exactly
  one profile. Still, confirm that week-profile carrier methods
  (`DeliveryParticipant` on the store's UPS, USPS and DHL carrier services) quote
  correctly on an MDS dev store.
- **International carts.** `intl-solo` (Cart Lock) reads the shipping address,
  not the Markets country, so it should be unaffected. Confirm on the dev store.

If the test shows an app profile can't reproduce today's checkout, Option B
(write market rates through `marketUpdate`, branch on `marketDrivenShipping`)
is the fallback. It needs `read_markets` and `write_markets`.

## Dev-store result (2026-12-07): PASS

Run by the owner on `kal-dev-tx0rl39f` (market-driven shipping on), following
`docs/mds_devstore_runbook.md`.

- **API path:** all checks passed. The carrier template was built from the
  store's carrier services (origin "Shop location"); a week profile
  ("Week of Jan 17–23, 2027") was created and is app-owned; assign and remove
  read back correctly; a write to General was refused.
- **Checkout** (A = Liquid on the week profile, B = Oxygen on the store's
  market rates, US address):

  | Cart | Cheapest option | Notes |
  |---|---|---|
  | B alone | USPS Media Mail $4.39 | 5 options, the store's market rates |
  | A alone | USPS Media Mail $4.39 | 16 options: every carrier service in the dev template, no duplicates, so only the week profile's rates |
  | A + B | **$8.78 = $4.39 + $4.39**, shown as "2 shipments" | Each shipment priced by its own source |

  This meets PRE-023 ("keep today's charge"): the preorder is charged its own
  shipping on top, and is not also charged a market rate.
- **Notes:**
  - The new checkout shows a mixed cart as "Your order will arrive in
    2 shipments", with a delivery estimate for each. For a real preorder the
    estimate (days, not weeks) will be misleading; same class of issue as
    today, worth a look in the theme or checkout messaging.
  - The dev template turns on every carrier service, which is why A alone
    listed FedEx and more. Production's template is a copy of General's
    actual services, so live checkout keeps today's options.
  - An earlier checkout run did not count: the setup had stopped on the
    location prompt, so nothing was on a week profile and the split came from
    a product stocked at another location.

## Phases (each is a kal-ops sub-issue of PRE-007)

| Phase | Work | Needs |
|---|---|---|
| 0. Ownership probe | Run the read-only probe; record which profiles are app-owned, which hold titles, the reference profile's owner, and the live scopes | Production credentials, read-only |
| 1. Checkout decision | Owner decides what a cart with a preorder and an in-stock title should show under MDS | Owner |
| 2. Preview dev store | Create a new dev store with the Market-driven shipping feature preview (it can't be added to an existing store), install the app, seed a location, carrier accounts and a few products | Owner, Shopify Dev Dashboard |
| 3. Code | Steps 1–4 of Option A above, with tests on `FakeSupabase` and a fake Shopify client | This repo |
| 4. Verify and attest | Run the read and write paths on the dev store; move remaining titles (step 5); submit Shopify's compatibility self-attestation form; let Shopify move the shop | Owner submits the form |

## Sources

- Shopify, "Upgrade your app for market-driven shipping",
  `shopify.dev/docs/apps/build/orders-fulfillment/market-driven-shipping/upgrade-your-app`
  (the guide the owner shared on 2026-12-07)
- Shopify changelog, "Merchant-owned delivery profile APIs are deprecated for
  market-driven shipping" (API 2026-07)
- Shopify changelog, "Admin GraphQL API now supports app-owned delivery
  profiles that cover all shippable items" (`coversAllItems`, API 2026-07)
- Shopify changelog, "Market-driven delivery profiles Admin API"
  (`Market.delivery`, `read_markets`/`write_markets`)
- `deliveryProfiles` query reference (`merchantOwnedOnly` argument)
- Shopify developer forum thread "Market-driven shipping is now in feature
  preview", staff replies on profiles and carrier rates
