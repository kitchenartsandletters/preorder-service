"""
Market-driven shipping guards (kal-ops PRE-025; docs/market_driven_shipping.md):
ownership loading, the merchant-write refusal, owner labels on the profile
list, the reference-owner check, the carrier template and the dev-store
carrier builder. Offline: a fake GraphQL client routes by operation.
"""

import asyncio

import pytest

import services.shipping_profiles as sp
from services.profile_ownership import (
    CARRIER_TEMPLATE_NAME,
    MerchantProfileWriteRefused,
    Ownership,
    assert_writable,
    is_preorder_profile_name,
    load_ownership,
)

GENERAL = "gid://shopify/DeliveryProfile/1"
HANDMADE = "gid://shopify/DeliveryProfile/2"
WEEK = "gid://shopify/DeliveryProfile/3"
PRINTFUL = "gid://shopify/DeliveryProfile/4"
TEMPLATE = "gid://shopify/DeliveryProfile/5"


def _node(gid, name, default=False):
    return {"node": {"id": gid, "name": name, "default": default,
                     "profileItems": {"edges": []}}, "cursor": gid}


def _participant_method(name, carrier, services):
    return {"node": {"name": name, "active": True, "rateProvider": {
        "__typename": "DeliveryParticipant", "carrierService": {"id": carrier},
        "participantServices": [{"name": s, "active": True} for s in services],
        "fixedFee": None, "percentageOfRateFee": None}}}


REFERENCE_PAYLOAD = {"deliveryProfile": {"id": GENERAL, "name": "General profile",
    "profileLocationGroups": [{"locationGroupZones": {"edges": [
        {"node": {"zone": {"name": "Domestic", "countries": [{"code": {"countryCode": "US"}}]},
                  "methodDefinitions": {"edges": [_participant_method("usps", "C1", ["Priority"])]}}},
        {"node": {"zone": {"name": "RoW", "countries": [{"code": {"restOfWorld": True}}]},
                  "methodDefinitions": {"edges": [_participant_method("usps", "C1", ["Intl"])]}}},
    ]}}]}}


class FakeShopify:
    def __init__(self, mds=False, merchant=(GENERAL, HANDMADE), profiles=None, extra_pages=False):
        self.mds = mds
        self.merchant = list(merchant)
        self.profiles = profiles if profiles is not None else [
            _node(GENERAL, "General profile", True), _node(HANDMADE, "October 13, 2026"),
            _node(WEEK, "Week of Dec 6–12, 2026"), _node(PRINTFUL, "Printful: Tshirts"),
        ]
        self.extra_pages = extra_pages
        self.sent = []

    async def graphql(self, query, variables=None):
        self.sent.append(query)
        if "ProfileOwnership" in query:
            ids = self.merchant
            if self.extra_pages:
                first = variables.get("cursor") is None
                ids = ids[:1] if first else ids[1:]
                return {"shop": {"features": {"marketDrivenShipping": self.mds}},
                        "deliveryProfiles": {"nodes": [{"id": i} for i in ids],
                                             "pageInfo": {"hasNextPage": first, "endCursor": "c1"}}}
            return {"shop": {"features": {"marketDrivenShipping": self.mds}},
                    "deliveryProfiles": {"nodes": [{"id": i} for i in ids],
                                         "pageInfo": {"hasNextPage": False}}}
        if "ListDeliveryProfiles" in query:
            return {"deliveryProfiles": {"edges": self.profiles, "pageInfo": {"hasNextPage": False}}}
        if "ReferenceProfileStructure" in query:
            return REFERENCE_PAYLOAD
        if "deliveryProfileCreate" in query:
            return {"deliveryProfileCreate": {"profile": {"id": TEMPLATE, "name": CARRIER_TEMPLATE_NAME},
                                              "userErrors": []}}
        if "deliveryProfileUpdate" in query:
            return {"deliveryProfileUpdate": {"profile": {"id": variables["id"], "name": "x"},
                                              "userErrors": []}}
        raise AssertionError(f"unexpected query: {query[:60]}")


def run(coro):
    return asyncio.run(coro)


# ── ownership ──────────────────────────────────────────────

def test_load_ownership_paginates_and_reads_mds():
    own = run(load_ownership(FakeShopify(mds=True, extra_pages=True)))
    assert own.market_driven_shipping is True
    assert own.merchant_ids == {GENERAL, HANDMADE}
    assert own.owner(GENERAL) == "merchant" and own.owner(WEEK) == "app"


def test_assert_writable_refuses_merchant_only():
    own = Ownership(False, frozenset({GENERAL}))
    with pytest.raises(MerchantProfileWriteRefused):
        assert_writable(own, GENERAL, "rename")
    assert_writable(own, WEEK, "rename")


@pytest.mark.parametrize("name,expected", [
    ("Week of Dec 6–12, 2026", True),
    ("Week of Aug 30 – Sep 5, 2026", True),
    ("October 21, 2026", True),
    (CARRIER_TEMPLATE_NAME, True),
    ("General profile", False),
    ("Printful: Tshirts (#PF-FRG1)", False),
    (None, False),
])
def test_is_preorder_profile_name(name, expected):
    assert is_preorder_profile_name(name) is expected


# ── writes are guarded ─────────────────────────────────────

@pytest.mark.parametrize("call", [
    lambda c: sp.assign_product_to_profile(c, GENERAL, 1, variant_gid="gid://shopify/ProductVariant/9"),
    lambda c: sp.remove_product_from_profile(c, HANDMADE, 1),
    lambda c: sp.rename_profile(c, GENERAL, "x"),
])
def test_merchant_writes_refused_before_any_mutation(call):
    fake = FakeShopify()
    with pytest.raises(MerchantProfileWriteRefused):
        run(call(fake))
    assert not any("deliveryProfileUpdate" in q for q in fake.sent)


def test_app_profile_write_goes_through():
    fake = FakeShopify()
    errs = run(sp.assign_product_to_profile(fake, WEEK, 1, variant_gid="gid://shopify/ProductVariant/9"))
    assert errs == [] and any("deliveryProfileUpdate" in q for q in fake.sent)


# ── list labels ────────────────────────────────────────────

def test_list_labels_owner_and_preorder_profiles():
    rows = {p["profile_gid"]: p for p in run(sp.list_shipping_profiles(FakeShopify()))}
    assert rows[GENERAL]["owner"] == "merchant" and not rows[GENERAL]["is_preorder_profile"]
    assert rows[HANDMADE]["owner"] == "merchant" and not rows[HANDMADE]["is_preorder_profile"]
    assert rows[WEEK]["owner"] == "app" and rows[WEEK]["is_preorder_profile"]
    # another app's profile is app-owned but not ours
    assert rows[PRINTFUL]["owner"] == "app" and not rows[PRINTFUL]["is_preorder_profile"]


# ── reference owner ────────────────────────────────────────

def test_merchant_reference_warns_before_mds():
    assert sp.check_reference_owner(Ownership(False, frozenset({GENERAL})), GENERAL) == "merchant"


def test_merchant_reference_refused_on_mds():
    with pytest.raises(ValueError, match="market-driven shipping"):
        sp.check_reference_owner(Ownership(True, frozenset({GENERAL})), GENERAL)


def test_app_reference_ok_on_mds():
    assert sp.check_reference_owner(Ownership(True, frozenset({GENERAL})), TEMPLATE) == "app"


def test_preview_reports_reference_owner():
    out = run(sp.preview_reference_clone(FakeShopify(), reference_gid=GENERAL))
    assert out["reference_owner"] == "merchant" and out["market_driven_shipping"] is False
    assert set(out["zones"]) == {"US", "World"}


# ── template builder ───────────────────────────────────────

def test_template_input_without_variant_and_location_override(monkeypatch):
    monkeypatch.setenv(sp.LOCATION_GID_ENV, "gid://shopify/Location/DEV")
    zm = {"US": [{"name": "usps"}], "World": [{"name": "usps"}]}
    built = sp._build_profile_template_input(CARRIER_TEMPLATE_NAME, None, zm)
    assert "variantsToAssociate" not in built
    assert built["locationGroupsToCreate"][0]["locations"] == ["gid://shopify/Location/DEV"]
    with_variant = sp._build_profile_template_input("Week of Dec 6–12, 2026", "V1", zm)
    assert with_variant["variantsToAssociate"] == ["V1"]


def test_location_defaults_to_production(monkeypatch):
    monkeypatch.delenv(sp.LOCATION_GID_ENV, raising=False)
    assert sp.location_gid() == sp.DEFAULT_LOCATION_GID


def test_carrier_template_dry_run_then_apply():
    fake = FakeShopify()
    dry = run(sp.create_carrier_template(fake, source_gid=GENERAL))
    assert dry["action"] == "dry_run" and dry["source_owner"] == "merchant"
    assert not any("deliveryProfileCreate" in q for q in fake.sent)
    made = run(sp.create_carrier_template(fake, source_gid=GENERAL, apply=True))
    assert made == {"action": "created", "profile_gid": TEMPLATE,
                    "name": CARRIER_TEMPLATE_NAME, "source_gid": GENERAL}


def test_carrier_template_is_idempotent():
    fake = FakeShopify(profiles=[_node(GENERAL, "General profile", True),
                                 _node(TEMPLATE, CARRIER_TEMPLATE_NAME)])
    out = run(sp.create_carrier_template(fake, source_gid=GENERAL, apply=True))
    assert out["action"] == "exists" and out["profile_gid"] == TEMPLATE
    assert not any("deliveryProfileCreate" in q for q in fake.sent)


def test_carrier_template_from_merchant_source_refused_on_mds():
    with pytest.raises(ValueError, match="market-driven shipping"):
        run(sp.create_carrier_template(FakeShopify(mds=True), source_gid=GENERAL, apply=True))


def test_zone_methods_from_available_carriers_payload():
    origin = "gid://shopify/Location/DEV"
    entries = [
        {"carrierService": {"id": "C-USPS", "name": "usps", "active": True,
                            "usServices": [{"name": "Priority"}, {"name": "Ground Advantage"}],
                            "worldServices": [{"name": "Priority Intl"}]},
         "locations": [{"id": origin}]},
        {"carrierService": {"id": "C-DHL", "name": "dhl_express", "active": True,
                            "usServices": [], "worldServices": [{"name": "Express Worldwide"}]},
         "locations": [{"id": origin}]},
        {"carrierService": {"id": "C-ELSEWHERE", "name": "ups_shipping", "active": True,
                            "usServices": [{"name": "Ground"}], "worldServices": []},
         "locations": [{"id": "gid://shopify/Location/OTHER"}]},
        {"carrierService": {"id": "C-OFF", "name": "off", "active": False,
                            "usServices": [{"name": "x"}], "worldServices": []},
         "locations": [{"id": origin}]},
    ]
    zm = sp._zone_methods_from_carriers_payload(entries, origin)
    assert [m["participant"]["carrierServiceId"] for m in zm["US"]] == ["C-USPS"]
    assert [m["participant"]["carrierServiceId"] for m in zm["World"]] == ["C-USPS", "C-DHL"]
    assert zm["US"][0]["participant"]["participantServices"] == [
        {"name": "Priority", "active": True}, {"name": "Ground Advantage", "active": True}]
