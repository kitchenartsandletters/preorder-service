#!/usr/bin/env python3
"""
scripts/mds_devstore_check.py — exercise the shipping-profile write path on the
market-driven shipping preview dev store (kal-ops PRE-026; see
docs/market_driven_shipping.md, "Testing on the dev store").

Runs ONLY on a store where shop.features.marketDrivenShipping is true, so it
can't touch production (which is not on market-driven shipping). It never uses
Supabase.

Steps (each prints PASS/FAIL):
  1. Ownership: MDS is on.
  2. Carrier template: SHIPPING_REFERENCE_PROFILE_GID must be the app-owned
     template (make it with scripts/create_carrier_template.py
     --from-available-carriers --apply).
  3. Create a week profile for --pub-date from the template, with product A.
  4. The new profile is app-owned (not in merchantOwnedOnly).
  5. Assign product B; read back: both on the profile.
  6. Remove product B; read back: only A.
  7. Re-assign B so the checkout test has two preorder titles (skip with --no-reassign).
  8. A merchant write is refused (General), with nothing sent to Shopify.

Then follow the printed checkout steps by hand.

Usage
-----
    export SHOP_URL=<dev-store>.myshopify.com SHOPIFY_CLIENT_ID=... SHOPIFY_CLIENT_SECRET=...
    export SHIPPING_LOCATION_GID=gid://shopify/Location/<dev store location id>
    export SHIPPING_REFERENCE_PROFILE_GID=<template gid>
    python scripts/mds_devstore_check.py --product-a <id> --product-b <id> --pub-date 2027-01-20
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

LOCATIONS_QUERY = "query DevStoreLocations { locations(first: 10) { nodes { id name } } }"


async def autodetect_location(client) -> None:
    """On the dev store only: if SHIPPING_LOCATION_GID is unset and the store
    has exactly one location, use it (production's default location does not
    exist there)."""
    import os
    if os.getenv("SHIPPING_LOCATION_GID"):
        return
    data = await client.graphql(query=LOCATIONS_QUERY) or {}
    nodes = ((data.get("locations") or {}).get("nodes")) or []
    if len(nodes) == 1:
        os.environ["SHIPPING_LOCATION_GID"] = nodes[0]["id"]
        print(f"      using the store's only location: {nodes[0]['name']} {nodes[0]['id']}")
    else:
        raise SystemExit("Set SHIPPING_LOCATION_GID; the store has these locations: "
                         + ", ".join(f"{n['name']} {n['id']}" for n in nodes))


RESULTS = []


def check(label: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {label}{('  — ' + detail) if detail else ''}")
    return ok


async def _product_ids(client, profile_gid):
    from services.shipping_profiles import get_profile_detail
    detail = await get_profile_detail(client, profile_gid)
    return {p["product_id"] for p in detail["products"]}


async def _run(args) -> int:
    from shopify_client import ShopifyClient
    from services.profile_ownership import (
        CARRIER_TEMPLATE_NAME, MerchantProfileWriteRefused, load_ownership,
    )
    from services.release_week import week_start_for, week_profile_name
    from services.shipping_profiles import (
        REFERENCE_PROFILE_GID_ENV, assign_product_to_profile, create_profile_from_template,
        get_profile_detail, get_variant_gid_for_product, list_shipping_profiles,
        remove_product_from_profile,
    )

    client = ShopifyClient()
    try:
        own = await load_ownership(client)
        if not check("shop is on market-driven shipping", own.market_driven_shipping,
                     "refusing to run anywhere else"):
            return 2

        await autodetect_location(client)
        ref = os.getenv(REFERENCE_PROFILE_GID_ENV)
        ref_ok = False
        if ref:
            detail = await get_profile_detail(client, ref)
            ref_ok = detail["name"] == CARRIER_TEMPLATE_NAME and not own.is_merchant(ref)
        if not check("reference is the app-owned carrier template", ref_ok,
                     ref or f"{REFERENCE_PROFILE_GID_ENV} unset"):
            return 1

        pub = date.fromisoformat(args.pub_date)
        name = week_profile_name(week_start_for(pub))
        existing = [p for p in await list_shipping_profiles(client, ownership=own)
                    if p["name"] == name and p["owner"] == "app"]
        if existing:
            gid = existing[0]["profile_gid"]
            print(f"      reusing existing {name!r} {gid}")
            await assign_product_to_profile(client, gid, args.product_a, ownership=own)
        else:
            variant = await get_variant_gid_for_product(client, args.product_a)
            created = await create_profile_from_template(client, name, variant)
            gid = created["profile_gid"]
        check(f"week profile {name!r} exists", bool(gid), gid)

        own = await load_ownership(client)
        check("new profile is app-owned", not own.is_merchant(gid))

        errs = await assign_product_to_profile(client, gid, args.product_b, ownership=own)
        ids = await _product_ids(client, gid)
        check("assign B", not errs and {args.product_a, args.product_b} <= ids, f"on profile: {sorted(ids)}")

        errs = await remove_product_from_profile(client, gid, args.product_b, ownership=own)
        ids = await _product_ids(client, gid)
        check("remove B", not errs and args.product_b not in ids and args.product_a in ids,
              f"on profile: {sorted(ids)}")

        if not args.no_reassign:
            errs = await assign_product_to_profile(client, gid, args.product_b, ownership=own)
            check("re-assign B for the checkout test", not errs)

        general = next(iter(own.merchant_ids), None)
        refused = False
        if general:
            try:
                await assign_product_to_profile(client, general, args.product_a, ownership=own)
            except MerchantProfileWriteRefused:
                refused = True
        check("merchant-profile write refused", refused, general or "no merchant profile found")
    finally:
        await client.close()

    print(f"""
Checkout test (by hand, on the dev store's storefront):
  1. Cart = product A (preorder, on {name!r}) + one in-stock product NOT on any
     preorder profile. Ship to a US address. Note every shipping option and price.
  2. Cart = the in-stock product alone. Note the options and prices.
  3. Cart = product A alone. Note the options and prices.
  PASS (decision PRE-023, "keep today's charge"): each option in (1) costs about
  (2) + (3), and (3) shows only the carrier rates from the week profile.
  FAIL: (1) costs the same as (2), or (3) also shows the store's market rates.
  4. Cart = product A + the in-stock product, ship to a non-US address: the
     intl-solo Cart Lock should block it (if Cart Lock is installed on the dev store).
""")
    return 0 if all(RESULTS) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Market-driven shipping dev-store check (writes to the dev store only).")
    ap.add_argument("--product-a", type=int, required=True, help="numeric product id of preorder title A")
    ap.add_argument("--product-b", type=int, required=True, help="numeric product id of preorder title B")
    ap.add_argument("--pub-date", required=True, help="YYYY-MM-DD; picks the release week")
    ap.add_argument("--no-reassign", action="store_true")
    return asyncio.run(_run(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
