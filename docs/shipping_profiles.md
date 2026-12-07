# Shipping Profile Management

How the preorder system groups preorder titles onto Shopify delivery profiles.
Code: `services/release_week.py`, `services/week_profiles.py`,
`services/week_migration.py`, `services/week_reconcile.py`, on top of the
Shopify primitive layer in `services/shipping_profiles.py`. Exposed through
`routes/admin_shipping.py` under `/admin/preorders/shipping/profiles`, and
driven from the Preorders → Shipping Profiles screen of the admin-dashboard,
which renders the results read-only.

Last verified against `main` 2026-12-07.

## Purpose

Preorder titles are grouped onto delivery profiles so fulfillment can be
tracked and priced per release. Since the week model, **one profile holds every
preorder whose pub date falls in the same Sunday–Saturday release week**. When
a title arrives or its pub date passes, it comes off its week profile and falls
back to the General (default) profile.

The week is the same Sun–Sat week NYT reporting uses; `services/release_week.py`
is the single definition.

## The week model (live)

- **Key.** A release week is identified by its `week_start` (the Sunday). The
  week↔profile mapping lives in `preorder.shipping_profile_week`
  (`profile_gid` primary key, `week_start` unique). There is no DDL for this
  table in `db/migrations/`; it exists only in production.
- **Name.** Display only, derived from `week_start` by `week_profile_name`:
  `Week of Aug 2–8, 2026`, `Week of Aug 30 – Sep 5, 2026`,
  `Week of Dec 28, 2025 – Jan 3, 2026`. Never parse a name back into a date.
- **Resolution** (`find_or_create_profile_for_week`), for a title's pub date:
  1. **Mapping table.** If the week maps to a profile that still exists, use
     it. A mapping whose Shopify profile was deleted is pruned, and resolution
     falls through.
  2. **Adopt by name.** A non-default profile already named for the week but
     not mapped (for example, made by hand) is recorded and used.
  3. **Create.** Mint a new profile from the template below, record the
     mapping, use it.

### Endpoints the dashboard calls

| Endpoint | Does |
|---|---|
| `GET /shipping/profiles` | List all delivery profiles |
| `POST /shipping/profiles/reconcile` | Read-only. Buckets active preorders against their week profile: `correctly_assigned`, `wrong_profile` (still on an old per-date profile, which is the migration to-do list), `arrived_should_detach`, `should_be_removed` (pub date passed), `exempt`, plus a `migration` progress block |
| `GET /shipping/profiles/week-plan` | Read-only. Which week profiles are needed, which titles move where, which per-date profiles would empty |
| `POST /shipping/profiles/week-apply` | Body `{week_start}` (must be a Sunday). Applies the plan for **one** week: ensures the profile exists, then assigns every title in that week. Preflights the reference clone before any create |
| `POST /shipping/profiles/week-assign/{product_id}` | Body `{pub_date, variant_gid?}`. The per-title counterpart to week-apply |
| `POST /shipping/profiles/remove/{product_id}` | Detach a title (it falls back to General) |
| `POST /shipping/profiles/{profile_id}/rename` | Rename a profile |

**Arrival wins.** A title with a live `inventory_arrival` record has physically
arrived and belongs on General, whatever its status or inventory sign. Reconcile
never puts an arrived title back on a week profile.

### Ownership: only app-owned profiles are written

Because of Shopify's market-driven shipping (`docs/market_driven_shipping.md`),
this service writes only to delivery profiles it owns
(`services/profile_ownership.py`, PRE-025):

- Every profile in `GET /shipping/profiles` carries `owner` (`merchant` or
  `app`, where `app` means any app, Printful and Printify included) and
  `is_preorder_profile` (app-owned and named like ours).
- Assign, remove and rename refuse a merchant-owned profile before sending
  anything to Shopify (`MerchantProfileWriteRefused`, HTTP 409).
- The week resolver never adopts a hand-made profile, and prunes a mapping
  that points at one. Week-plan and reconcile only match app-owned profiles
  by name.
- `remove` only looks at this service's own profiles, so a product on another
  app's profile is left alone.

### Legacy per-date endpoints (removed)

The earlier model put each pub date on its own profile named "Month Day, Year"
(for example "October 21, 2026") and resolved it by exact name, then by
repurposing an empty past-dated profile, then by creating one. Its endpoints
(`POST /shipping/profiles/assign/{product_id}`,
`GET /shipping/profiles/by-date/{pub_date}`,
`POST /shipping/profiles/create-direct`) and the resolver behind them were
removed in PRE-025, because repurposing could rename or assign into
merchant-owned profiles. The dashboard had stopped calling them. Profiles left
on the old per-date names are what `wrong_profile` and the week plan's emptied
list report.

## Canonical profile structure

Every preorder profile (week or legacy date) has an identical shape, verified
from live Shopify GraphQL. New profiles replicate it via
`create_profile_from_template` and `_build_profile_template_input`.

- **Location group:** single location
  `gid://shopify/Location/40052293765` (Kitchen Arts & Letters).
  `SHIPPING_LOCATION_GID` overrides it (used on the dev store).
- **Zones:** two
  - **US** — country `US` with `includeAllProvinces: true` (see below);
    methods `ups_shipping`, `usps`
  - **World** — `restOfWorld: true`; methods `ups_shipping`, `usps`,
    `dhl_ecommerce`, `dhl_express`
- **Rates:** all `DeliveryParticipant` (carrier-calculated), referencing
  store-level carrier services.

### Carrier service IDs (store-level constants)

| Method name      | Carrier service GID                                    |
|------------------|--------------------------------------------------------|
| `ups_shipping`   | `gid://shopify/DeliveryCarrierService/33373421701`     |
| `usps`           | `gid://shopify/DeliveryCarrierService/33373356165`     |
| `dhl_ecommerce`  | `gid://shopify/DeliveryCarrierService/57607979141`     |
| `dhl_express`    | `gid://shopify/DeliveryCarrierService/33373388933`     |

These IDs are stable across all profiles in the store. They are kept in
`services/shipping_profiles.py` for reference only: the create path no longer
uses them directly, because it clones carrier methods from a reference profile
(next sections).

### US province requirement

Shopify requires the US country in a shipping zone to have provinces
associated — creating a US zone with only `{"code": "US"}` fails with:

> Cannot save zone. Country: 'United States' must have at least one province
> associated.

The fix is to set `includeAllProvinces: true` on the US country input. This
tells Shopify to cover every US province without listing any:

```json
{"code": "US", "includeAllProvinces": true}
```

This is the intended mechanism, confirmed via `DeliveryCountryInput`
introspection. It is what `_build_profile_template_input` emits today. The
World zone (`restOfWorld: true`) needs no provinces.

> **Superseded approach.** An earlier fix enumerated all 63 province codes
> (50 states + DC + territories + armed forces + Pacific affiliated states) in
> a `provinces: [{"code": "AL"}, ...]` array, held in a `US_PROVINCE_CODES`
> constant. That satisfied Shopify but was brittle and verbose;
> `includeAllProvinces: true` replaces it. There is no longer a province-code
> list in `services/shipping_profiles.py`.

### Carrier methods are cloned from a reference profile

New profiles do not build their carrier methods from the constants above. The
create path reads the profile named by `SHIPPING_REFERENCE_PROFILE_GID` (a
known-good, fully serviced profile with US and World zones) and clones its US
and World method definitions: participant services, fees and flags. Zone
geography stays fixed as described above.

The reference should be the **carrier template**: an empty, app-owned profile
named "Preorder carrier template (do not delete)", made once by
`scripts/create_carrier_template.py` from General. Until it is set, the
reference is General, which is merchant-owned: that only logs a warning while
the shop is on legacy shipping, and is refused once it is on market-driven
shipping (its rates would be a stale snapshot).

It refuses rather than creating a half-serviced profile:
- `SHIPPING_REFERENCE_PROFILE_GID` unset → error.
- Reference not found, or it yields no serviced US or World zone → error.
- Reference merchant-owned on a market-driven-shipping shop → error.

`GET /shipping/profiles/reference-preview` shows what would be cloned without
creating anything, plus `reference_owner` and `market_driven_shipping`, and
`week-apply` runs the same check before any create.

> **Superseded approach (Path A).** Profiles were once created with
> `participant: { carrierServiceId }` only, letting each carrier account apply
> its default services. Cloning from the reference replaced it, so new profiles
> match existing ones at checkout.

## GraphQL reference

Read a profile's full zone/method structure:

```graphql
query {
  deliveryProfile(id: "gid://shopify/DeliveryProfile/<id>") {
    profileLocationGroups {
      locationGroupZones(first: 5) {
        edges { node { zone {
          name
          countries { code { countryCode restOfWorld } provinces { code name } }
        } } }
      }
    }
  }
}
```

Create a profile: `deliveryProfileCreate(profile: DeliveryProfileInput!)` — see
`CREATE_PROFILE_MUTATION` and `_build_profile_template_input` in
`services/shipping_profiles.py`.

## Auth & deployment

- Shopify auth is the OAuth client-credentials grant (`shopify_token.py`), through
  the async `ShopifyClient`;
  `SHOPIFY_ACCESS_TOKEN` is retired.
- `preorder-service` deploys to Railway from GitHub; changes land via PR.
- Admin token: `X-Admin-Token` = `PREORDER_ADMIN_TOKEN`.
- For the endpoints the dashboard calls, see "Endpoints the dashboard calls"
  above.

## Known risk

Shopify's market-driven shipping becomes mandatory for all shops on
2027-07-01, and writes to merchant-owned delivery profiles may then succeed
silently while changing nothing. The week profiles are app-owned (probe,
2026-12-07), and the code now writes only to app-owned profiles. The audit, the recommended path (an app-owned profile integration)
and the phases are in `docs/market_driven_shipping.md`; see also DOCS_STATUS
Landmine 11. Until that ships, nobody opts the shop into market-driven shipping.
