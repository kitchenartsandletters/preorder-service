#!/usr/bin/env python3
"""
scripts/probe_mds_ownership.py — read-only probe for the market-driven shipping
migration (kal-ops PRE-022 / PRE-024; docs/market_driven_shipping.md).

Answers, for whatever store SHOP_URL points at:
  - Is the shop on market-driven shipping? (shop.features.marketDrivenShipping)
  - Which access scopes does this app have on it?
  - Which delivery profiles does Shopify count as merchant-owned vs app-owned?
    "app" means "not merchant-owned": Shopify does not say WHICH app, so a
    profile made by another app (Printful, Printify, ...) is also "app". Tell
    ours apart by name ("Week of ..." and this service's per-date names).
    (deliveryProfiles(merchantOwnedOnly: true) vs the unfiltered list)
  - How many variants sit on each profile, and is it the default (General)?
  - Optionally, who owns SHIPPING_REFERENCE_PROFILE_GID.

READ-ONLY by construction: it sends only the `query` operations defined below
and refuses any text containing `mutation`. It prints profile GIDs, names and
counts only — no customer data. It never prints the token.

Usage
-----
    # dev store (MDS preview)
    SHOP_URL=<dev-store>.myshopify.com SHOPIFY_CLIENT_ID=... SHOPIFY_CLIENT_SECRET=... \
        python scripts/probe_mds_ownership.py
    # production, with Railway's env
    railway run python scripts/probe_mds_ownership.py
    # machine-readable
    python scripts/probe_mds_ownership.py --json

Exit code: 0 = probe ran; 2 = setup or API problem.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from shopify_version import get_api_version  # noqa: E402

SHOP_QUERY = """
query ProbeShop {
  shop { name features { marketDrivenShipping } }
  currentAppInstallation { accessScopes { handle } }
}
"""

PROFILES_QUERY = """
query ProbeProfiles($cursor: String, $merchantOnly: Boolean) {
  deliveryProfiles(first: 50, after: $cursor, merchantOwnedOnly: $merchantOnly) {
    nodes {
      id
      name
      default
      coversAllItems
      productVariantsCount { count }
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""

# Scopes that matter for the migration paths in docs/market_driven_shipping.md.
SCOPES_OF_INTEREST = ["read_shipping", "write_shipping", "read_markets", "write_markets",
                      "read_product_listings"]


def _assert_read_only(text: str) -> None:
    if "mutation" in text.lower():
        raise RuntimeError("probe refuses to send a mutation")


def classify_profiles(all_profiles: List[Dict[str, Any]],
                      merchant_ids: Set[str],
                      reference_gid: Optional[str] = None) -> List[Dict[str, Any]]:
    """Label each profile app- or merchant-owned. Pure; unit-tested offline."""
    rows = []
    for p in all_profiles:
        count = ((p.get("productVariantsCount") or {}).get("count"))
        rows.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "default": bool(p.get("default")),
            "owner": "merchant" if p.get("id") in merchant_ids else "app",
            "variants": count,
            "covers_all_items": bool(p.get("coversAllItems")),
            "is_reference": bool(reference_gid) and p.get("id") == reference_gid,
        })
    rows.sort(key=lambda r: (r["owner"] != "merchant", not r["default"], r["name"] or ""))
    return rows


def summarize(shop: Dict[str, Any], rows: List[Dict[str, Any]],
              reference_gid: Optional[str]) -> Dict[str, Any]:
    scopes = sorted(s.get("handle") for s in
                    ((shop.get("currentAppInstallation") or {}).get("accessScopes") or []))
    mds = (((shop.get("shop") or {}).get("features") or {}).get("marketDrivenShipping"))
    ref = None
    if reference_gid:
        match = [r for r in rows if r["id"] == reference_gid]
        ref = {"gid": reference_gid, "owner": match[0]["owner"] if match else "not found"}
    return {
        "market_driven_shipping": mds,
        "scopes": scopes,
        "scopes_of_interest": {s: s in scopes for s in SCOPES_OF_INTEREST},
        "profiles": rows,
        "counts": {
            "merchant": sum(1 for r in rows if r["owner"] == "merchant"),
            "app": sum(1 for r in rows if r["owner"] == "app"),
            "merchant_holding_titles": sum(1 for r in rows if r["owner"] == "merchant"
                                           and not r["default"] and (r["variants"] or 0) > 0),
        },
        "reference_profile": ref,
    }


def _post(client, domain: str, token: str, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
    _assert_read_only(query)
    url = f"https://{domain}/admin/api/{get_api_version()}/graphql.json"
    for attempt in range(4):
        resp = client.post(url, json={"query": query, "variables": variables},
                           headers={"X-Shopify-Access-Token": token,
                                    "Content-Type": "application/json"})
        body = resp.json() if resp.content else {}
        codes = {(e.get("extensions") or {}).get("code") for e in body.get("errors") or []}
        if resp.status_code == 429 or "THROTTLED" in codes:
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code != 200 or body.get("errors"):
            raise RuntimeError(f"GraphQL error status={resp.status_code} "
                               f"errors={json.dumps(body.get('errors'))[:500]}")
        return body.get("data") or {}
    raise RuntimeError("throttled; try again")


def _all_profiles(client, domain, token, merchant_only: bool) -> List[Dict[str, Any]]:
    out, cursor = [], None
    while True:
        data = _post(client, domain, token, PROFILES_QUERY,
                     {"cursor": cursor, "merchantOnly": merchant_only})
        conn = data.get("deliveryProfiles") or {}
        out.extend(conn.get("nodes") or [])
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            return out
        cursor = page.get("endCursor")


def _print_text(s: Dict[str, Any], domain: str) -> None:
    print(f"store: {domain}   api: {get_api_version()}")
    print(f"marketDrivenShipping: {s['market_driven_shipping']}")
    print("scopes of interest: " + ", ".join(
        f"{k}={'yes' if v else 'no'}" for k, v in s["scopes_of_interest"].items()))
    print(f"all scopes: {', '.join(s['scopes'])}")
    c = s["counts"]
    print(f"profiles: {c['merchant']} merchant-owned, {c['app']} app-owned (any app); "
          f"{c['merchant_holding_titles']} non-default merchant profiles hold variants")
    if s["reference_profile"]:
        print(f"reference profile {s['reference_profile']['gid']}: "
              f"{s['reference_profile']['owner']}")
    print()
    print(f"{'owner':9} {'default':7} {'variants':>8}  {'all':3}  id / name")
    for r in s["profiles"]:
        print(f"{r['owner']:9} {'yes' if r['default'] else '':7} "
              f"{'' if r['variants'] is None else r['variants']:>8}  "
              f"{'yes' if r['covers_all_items'] else '':3}  {r['id']}  {r['name']}"
              f"{'  [reference]' if r['is_reference'] else ''}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = ap.parse_args(argv)

    import httpx
    from shopify_token import get_token_sync, _load_config

    try:
        domain = _load_config().domain
        token = get_token_sync()
        reference_gid = os.getenv("SHIPPING_REFERENCE_PROFILE_GID")
        with httpx.Client(timeout=60) as client:
            shop = _post(client, domain, token, SHOP_QUERY, {})
            all_p = _all_profiles(client, domain, token, merchant_only=False)
            merchant = _all_profiles(client, domain, token, merchant_only=True)
    except Exception as e:  # setup or API problem
        print(f"probe failed: {e}", file=sys.stderr)
        return 2

    rows = classify_profiles(all_p, {p.get("id") for p in merchant}, reference_gid)
    s = summarize(shop, rows, reference_gid)
    if args.json:
        print(json.dumps({"store": domain, **s}, indent=2))
    else:
        _print_text(s, domain)
    return 0


if __name__ == "__main__":
    sys.exit(main())
