#!/usr/bin/env python3
"""
scripts/create_carrier_template.py — create the empty, app-owned carrier
template profile that new week profiles clone their carrier methods from
(kal-ops PRE-025 step 2; docs/market_driven_shipping.md).

Why: SHIPPING_REFERENCE_PROFILE_GID points at General, a merchant-owned
profile. On a market-driven-shipping shop its rates may be a stale snapshot,
and the create path refuses it. The template is a profile this app owns, with
the same US + World carrier methods and no products.

DRY RUN by default: prints what it would create. --apply creates it. Idempotent:
if an app-owned template already exists, it prints that one and creates nothing.

Usage
-----
    # production (before the shop moves): clone from the current reference (General)
    python scripts/create_carrier_template.py            # dry run
    python scripts/create_carrier_template.py --apply
    # then set SHIPPING_REFERENCE_PROFILE_GID to the printed GID in Railway.

    # MDS dev store: no app-owned profile to clone yet, so build from the
    # store's carrier services (all offered services active)
    SHIPPING_LOCATION_GID=gid://shopify/Location/<id> \
        python scripts/create_carrier_template.py --from-available-carriers --apply

Env: SHOP_URL, SHOPIFY_CLIENT_ID, SHOPIFY_CLIENT_SECRET; optional
SHIPPING_REFERENCE_PROFILE_GID (default source), SHIPPING_LOCATION_GID.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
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



async def _run(args) -> int:
    from shopify_client import ShopifyClient
    from services.shipping_profiles import create_carrier_template

    client = ShopifyClient()
    try:
        if args.from_available_carriers:
            await autodetect_location(client)
        result = await create_carrier_template(
            client,
            source_gid=args.source,
            apply=args.apply,
            from_available_carriers=args.from_available_carriers,
        )
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    finally:
        await client.close()

    action = result["action"]
    if action == "exists":
        print(f"Template already exists: {result['profile_gid']}  ({result['name']})")
    elif action == "dry_run":
        print(f"DRY RUN. Would create '{result['name']}' from {result['source_gid']} "
              f"({result['source_owner']}):")
        print(json.dumps(result["zones"], indent=2))
        print("\nRe-run with --apply to create it.")
    else:
        print(f"Created {result['profile_gid']}  ({result['name']}) from {result['source_gid']}")
    if action in ("exists", "created"):
        print(f"\nNext: set SHIPPING_REFERENCE_PROFILE_GID={result['profile_gid']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Create the app-owned carrier template profile.")
    ap.add_argument("--apply", action="store_true", help="create it (default is a dry run)")
    ap.add_argument("--source", help="profile GID to clone from (default: SHIPPING_REFERENCE_PROFILE_GID)")
    ap.add_argument("--from-available-carriers", action="store_true",
                    help="build from the store's carrier services instead of a profile")
    return asyncio.run(_run(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
