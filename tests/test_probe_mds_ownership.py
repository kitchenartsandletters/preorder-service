"""Offline tests for scripts/probe_mds_ownership.py (read-only MDS probe)."""

import pytest

from scripts import probe_mds_ownership as probe

GENERAL = "gid://shopify/DeliveryProfile/1"
WEEK = "gid://shopify/DeliveryProfile/2"
HANDMADE = "gid://shopify/DeliveryProfile/3"

ALL = [
    {"id": WEEK, "name": "Week of Oct 4–10, 2026", "default": False,
     "coversAllItems": False, "productVariantsCount": {"count": 3}},
    {"id": GENERAL, "name": "General", "default": True,
     "coversAllItems": False, "productVariantsCount": {"count": 900}},
    {"id": HANDMADE, "name": "October 21, 2026", "default": False,
     "coversAllItems": False, "productVariantsCount": {"count": 2}},
]


def test_classifies_by_merchant_owned_only_membership():
    rows = probe.classify_profiles(ALL, {GENERAL, HANDMADE}, reference_gid=GENERAL)
    owners = {r["id"]: r["owner"] for r in rows}
    assert owners == {GENERAL: "merchant", HANDMADE: "merchant", WEEK: "app"}
    assert [r["id"] for r in rows if r["is_reference"]] == [GENERAL]
    # merchant default first, app last
    assert rows[0]["id"] == GENERAL and rows[-1]["id"] == WEEK


def test_summary_counts_scopes_and_reference():
    rows = probe.classify_profiles(ALL, {GENERAL, HANDMADE}, reference_gid=GENERAL)
    shop = {"shop": {"features": {"marketDrivenShipping": True}},
            "currentAppInstallation": {"accessScopes": [{"handle": "write_shipping"},
                                                         {"handle": "read_shipping"}]}}
    s = probe.summarize(shop, rows, GENERAL)
    assert s["market_driven_shipping"] is True
    assert s["scopes_of_interest"]["write_shipping"] is True
    assert s["scopes_of_interest"]["read_markets"] is False
    assert s["counts"] == {"merchant": 2, "app": 1, "merchant_holding_titles": 1}
    assert s["reference_profile"] == {"gid": GENERAL, "owner": "merchant"}


def test_unknown_reference_reported_not_found():
    rows = probe.classify_profiles(ALL, set(), reference_gid=None)
    s = probe.summarize({}, rows, "gid://shopify/DeliveryProfile/999")
    assert s["reference_profile"]["owner"] == "not found"


def test_refuses_mutations():
    with pytest.raises(RuntimeError):
        probe._assert_read_only("mutation x { deliveryProfileRemove(id: 1) { job { id } } }")
    for q in (probe.SHOP_QUERY, probe.PROFILES_QUERY):
        probe._assert_read_only(q)
