"""The MCP tools filter and order what the API returns; they add no figure of their own."""

import httpx
from commercelogica_mcp import server

ENVELOPE = {"license": "CC BY 4.0", "attribution": "Source: Commercelogica", "generated_at": "2026-12-21T18:00:00+00:00"}


def _plan(name, monthly, tiers=(), unit="contacts", sold_from=None):
    return {
        "name": name, "price_monthly": monthly, "price_annual_monthly": None, "currency": "USD",
        "price_is_from": bool(tiers), "price_note": None if monthly is not None else "Quote only",
        "billing_basis": unit if tiers else None, "limits": None, "extra_fees": None,
        "sold_from_volume": sold_from,
        "tiers": [{"volume_up_to": v, "unit": unit, "price_monthly": p, "price_annual_monthly": None} for v, p in tiers],
        "source_url": "https://vendor.example/pricing", "checked_on": "2026-12-21",
    }


def _tool(slug, plans, start=None, free=False):
    return {
        "slug": slug, "name": slug.title(), "category": "email-marketing", "category_name": "Email Marketing",
        "review_url": f"https://commercelogica.com/reviews/{slug}-review/", "pricing_url": None, "score": 8.0,
        "starting_price_monthly": start, "currency": "USD", "free_plan": free, "checked_on": "2026-12-21",
        "plans": plans, "alternatives_url": None, "alternatives": [],
    }


TOOLS = {
    "mailer": _tool("mailer", [_plan("Free", 0), _plan("Pro", 20, [(500, 20), (5000, 75), (10000, 110)]),
                               _plan("Plus", 50, [(5000, 60), (10000, 150)], sold_from=1000)], 20, True),
    "shipper": _tool("shipper", [_plan("Starter", 9, [(50, 9), (500, 29)], unit="labels")], 9),
    "quote": _tool("quote", [_plan("Enterprise", None)]),
}
CATEGORIES = [
    {"slug": "email-marketing", "name": "Email Marketing", "tool_count": 2},
    {"slug": "sms-marketing", "name": "SMS Marketing", "tool_count": 1},
    {"slug": "shipping-software", "name": "Shipping Software", "tool_count": 1},
]


def _client(seen=None):
    def handler(request):
        path, params = request.url.path, dict(request.url.params)
        if seen is not None:
            seen.append((path, params))
        if path == "/api/v1/categories/":
            return httpx.Response(200, json={**ENVELOPE, "data": CATEGORIES})
        if path == "/api/v1/tools/":
            rows = [{k: v for k, v in t.items() if k not in ("plans", "alternatives", "alternatives_url")}
                    for t in TOOLS.values()]
            if "q" in params:
                rows = [r for r in rows if params["q"].lower() in r["name"].lower()]
            if params.get("category") == "shipping-software":
                rows = [r for r in rows if r["slug"] == "shipper"]
            elif "category" in params:
                rows = [r for r in rows if r["slug"] != "shipper"]
            return httpx.Response(200, json={**ENVELOPE, "data": rows})
        if path.startswith("/api/v1/tools/"):
            slug = path.split("/")[4]
            if slug in TOOLS:
                return httpx.Response(200, json={**ENVELOPE, "data": TOOLS[slug]})
            return httpx.Response(404, json={"error": "no published tool"})
        if path == "/api/v1/fees/marketplaces/":
            if params.get("platform") not in (None, "etsy"):
                return httpx.Response(404, json={"error": "unknown platform"})
            row = {"platform": "etsy", "name": "Etsy", "scope": "US", "guide_url": "https://commercelogica.com/guides/etsy-fees/",
                   "options": [{"id": "offsite_ads", "default": "none", "choices": [{"value": "none"}]}],
                   "notes": [], "sources": [{"url": "https://www.etsy.com/legal/fees/", "checked_on": "2026-12-18"}],
                   "checked_on": "2026-12-18"}
            if "item_price" in params:
                row["estimate"] = {"seller_fees": 3.78, "label": "our calculation from the published rates"}
            return httpx.Response(200, json={**ENVELOPE, "data": {"currency": "USD", "rounding": "half-up", "platforms": [row]}})
        return httpx.Response(404)

    return httpx.Client(base_url="https://api.test/api/v1", transport=httpx.MockTransport(handler))


def test_compare_picks_cheapest_covering_step_and_skips_other_bases():
    result = server.compare(["Mailer", "shipper", "nobody"], volume=5000, basis="contacts", client=_client())
    mailer, shipper, nobody = result["results"]
    assert mailer["at_volume"]["cheapest"]["plan"] == "Plus"  # $60 at 5,000 beats Pro's $75
    assert mailer["at_volume"]["cheapest"]["price_monthly"] == 60
    assert [h["plan"] for h in mailer["at_volume"]["covering_plans"]] == ["Plus", "Pro"]
    assert "not contacts" in shipper["at_volume"]["note"]
    assert nobody["found"] is False
    assert "CC BY 4.0" in result["credit"]


def test_compare_respects_sold_from_and_top_step():
    low = server.compare(["mailer"], volume=400, basis="contacts", client=_client())["results"][0]
    assert [h["plan"] for h in low["at_volume"]["covering_plans"]] == ["Pro"]  # Plus is sold from 1,000
    high = server.compare(["mailer"], volume=50000, basis="contacts", client=_client())["results"][0]
    assert high["at_volume"]["cheapest"] is None
    assert "may quote" in high["at_volume"]["note"]


def test_find_tools_by_words_sorted_and_filtered():
    result = server.find("email marketing", client=_client())
    assert result["categories"] == ["email-marketing"]
    assert [r["slug"] for r in result["results"]] == ["mailer", "quote"]  # no published price last
    cheap = server.find("email", max_monthly_price=10, client=_client())
    assert cheap["results"] == []
    free = server.find("email", free_plan=True, client=_client())
    assert [r["slug"] for r in free["results"]] == ["mailer"]
    labels = server.find("shipping labels", client=_client())
    assert [r["slug"] for r in labels["results"]] == ["shipper"]


def test_tool_pricing_found_and_unknown():
    found = server.tool_pricing("Mailer", client=_client())
    assert found["found"] is True and found["plans"][0]["checked_on"] == "2026-12-21"
    assert server.tool_pricing("Nobody", client=_client())["found"] is False


def test_marketplace_fees_pass_the_sale_to_the_api():
    seen = []
    result = server.marketplace_fees("Etsy", 30, 5, client=_client(seen))
    assert seen[-1] == ("/api/v1/fees/marketplaces/", {"platform": "etsy", "item_price": "30.00", "shipping_charged": "5.00"})
    assert result["estimate"]["seller_fees"] == 3.78
    assert "our calculation" in result["estimate"]["label"]
    assert result["checked_on"] == "2026-12-18"
    unknown = server.marketplace_fees("Shopify", 30, client=_client())
    assert unknown["found"] is False and unknown["platforms"] == ["etsy"]
