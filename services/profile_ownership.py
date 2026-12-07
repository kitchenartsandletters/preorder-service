"""
services/profile_ownership.py — who owns a delivery profile, and whether this
service may write to it.

Market-driven shipping (docs/market_driven_shipping.md, kal-ops PRE-007):
on a shop that has moved to market-driven shipping, reads of MERCHANT-owned
delivery profiles may be stale and writes to them may "succeed" while changing
nothing. App-owned profiles keep working. So this service only writes to
profiles that are not merchant-owned, and only reads merchant profiles where it
says so.

Ownership comes from Shopify: `deliveryProfiles(merchantOwnedOnly: true)` lists
the profiles the merchant created. Anything else is app-owned, but Shopify
does not say WHICH app — Printful's or Printify's profiles are "app-owned" too.
`is_preorder_profile_name` narrows "app-owned" to the profiles this service
makes (week names, legacy "Month Day, Year" names, the carrier template).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, FrozenSet, Optional

logger = logging.getLogger(__name__)

# The empty, app-owned profile new week profiles clone their carrier methods
# from (PRE-025 step 2). Created once by scripts/create_carrier_template.py;
# its GID then goes in SHIPPING_REFERENCE_PROFILE_GID.
CARRIER_TEMPLATE_NAME = "Preorder carrier template (do not delete)"

OWNERSHIP_QUERY = """
query ProfileOwnership($cursor: String) {
  shop { features { marketDrivenShipping } }
  deliveryProfiles(first: 50, after: $cursor, merchantOwnedOnly: true) {
    nodes { id }
    pageInfo { hasNextPage endCursor }
  }
}
"""

_WEEK_NAME = re.compile(r"^Week of [A-Z][a-z]{2} \d{1,2}")


class MerchantProfileWriteRefused(ValueError):
    """Raised instead of writing to a merchant-owned delivery profile."""


@dataclass(frozen=True)
class Ownership:
    market_driven_shipping: bool
    merchant_ids: FrozenSet[str] = field(default_factory=frozenset)

    def is_merchant(self, profile_gid: Optional[str]) -> bool:
        return bool(profile_gid) and profile_gid in self.merchant_ids

    def owner(self, profile_gid: Optional[str]) -> str:
        return "merchant" if self.is_merchant(profile_gid) else "app"


async def load_ownership(client: Any) -> Ownership:
    """One paginated read: the MDS flag plus every merchant-owned profile id."""
    ids = set()
    mds = False
    cursor = None
    while True:
        result = await client.graphql(query=OWNERSHIP_QUERY, variables={"cursor": cursor}) or {}
        mds = bool((((result.get("shop") or {}).get("features") or {}).get("marketDrivenShipping")))
        conn = result.get("deliveryProfiles") or {}
        ids.update(n.get("id") for n in (conn.get("nodes") or []) if n.get("id"))
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            break
        cursor = page.get("endCursor")
    return Ownership(market_driven_shipping=mds, merchant_ids=frozenset(ids))


def assert_writable(ownership: Ownership, profile_gid: str, action: str) -> None:
    """Refuse any write to a merchant-owned profile.

    Merchant profiles are never written, MDS or not: Shopify's upgrade path is
    to stop writing them, and on an MDS shop such a write is silently dropped.
    """
    if ownership.is_merchant(profile_gid):
        raise MerchantProfileWriteRefused(
            f"Refusing to {action} merchant-owned delivery profile {profile_gid}. "
            f"This service only writes to app-owned profiles "
            f"(market-driven shipping; see docs/market_driven_shipping.md)."
        )


def is_preorder_profile_name(name: Optional[str]) -> bool:
    """True for names this service gives profiles: 'Week of …', the legacy
    'Month Day, Year', and the carrier template."""
    if not name:
        return False
    if _WEEK_NAME.match(name) or name == CARRIER_TEMPLATE_NAME:
        return True
    try:
        datetime.strptime(name, "%B %d, %Y")
        return True
    except ValueError:
        return False
