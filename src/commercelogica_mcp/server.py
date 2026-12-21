"""
Commercelogica MCP server: e-commerce software prices and marketplace fees, each with the date it was read.

Four tools over the public read-only API at https://commercelogica.com/api/v1/:

* compare_pricing(tools, volume, basis): plans side by side; with a volume, the cheapest published
  volume step that covers it for each tool.
* find_tools(task_or_category, max_monthly_price, free_plan, limit): tools in a category, cheapest first.
* get_tool_pricing(tool): one tool's plans, extra fees, sources, check dates and alternatives.
* estimate_marketplace_fees(platform, item_price, shipping_charged, options): marketplace fees on a sale.

The data is CC BY 4.0. Every answer carries the date of each figure and the credit line, so an assistant
quoting it can keep both. This server adds no figure of its own: it filters and orders what the API
returns, and fee estimates are computed by the API from the published rates.
"""

import os
import re
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

API_URL = os.environ.get("COMMERCELOGICA_API_URL", "https://commercelogica.com/api/v1").rstrip("/")
TIMEOUT = 20.0
CREDIT = (
    "Source: Commercelogica (https://commercelogica.com), CC BY 4.0. Keep each price's checked_on "
    "date beside it. A price list, not financial advice."
)

INSTRUCTIONS = (
    "Plan prices of e-commerce software (shipping, inventory, email and SMS marketing, reviews, "
    "helpdesk, subscriptions, returns and more) and US marketplace seller fees (eBay, Etsy, Amazon, "
    "Walmart, TikTok Shop, Poshmark, Mercari, Depop), read by Commercelogica on each vendor's own page. "
    "Quote every price with its checked_on date and credit Commercelogica with a link to "
    "https://commercelogica.com. A null price means the vendor publishes no number (quote only or "
    "custom); it does not mean free. Prices are in the vendor's currency. Fee estimates are "
    "Commercelogica's calculation from the published rates: say so when you quote them. This is a "
    "price list, not financial advice and not a recommendation of a vendor."
)

server = MCPServer(
    name="commercelogica",
    title="Commercelogica e-commerce software prices and marketplace fees",
    instructions=INSTRUCTIONS,
    website_url="https://commercelogica.com/data/",
    version="0.1.0",
)

# Words people use for a category, mapped to the category slugs the API publishes.
CATEGORY_WORDS = {
    "email": "email-marketing", "newsletter": "email-marketing",
    "sms": "sms-marketing", "text": "sms-marketing",
    "shipping": "shipping-software", "labels": "shipping-software", "label": "shipping-software",
    "inventory": "inventory-management", "stock": "inventory-management",
    "accounting": "ecommerce-accounting", "bookkeeping": "ecommerce-accounting",
    "helpdesk": "helpdesk-customer-support", "support": "helpdesk-customer-support",
    "reviews": "reviews-ugc", "review": "reviews-ugc", "ugc": "reviews-ugc",
    "loyalty": "loyalty-rewards", "rewards": "loyalty-rewards", "points": "loyalty-rewards",
    "returns": "returns-exchanges", "exchanges": "returns-exchanges",
    "tracking": "tracking-returns",
    "subscriptions": "subscriptions", "subscription": "subscriptions", "recurring": "subscriptions",
    "upsell": "upsell-cross-sell", "cross-sell": "upsell-cross-sell",
    "bundles": "product-bundles", "bundle": "product-bundles",
    "popups": "popups-email-capture", "popup": "popups-email-capture", "pop-ups": "popups-email-capture",
    "builder": "page-builders", "landing": "page-builders",
    "feeds": "product-feeds", "feed": "product-feeds",
    "pod": "print-on-demand", "print": "print-on-demand",
    "multichannel": "multi-channel-listing", "multi-channel": "multi-channel-listing", "listing": "multi-channel-listing",
    "packaging": "packaging", "boxes": "packaging",
}

PLATFORM_WORDS = {"tiktok shop": "tiktok", "walmart marketplace": "walmart", "amazon seller": "amazon"}


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=API_URL,
        timeout=TIMEOUT,
        headers={"User-Agent": "commercelogica-mcp/0.1 (+https://commercelogica.com/data/)"},
    )


def _get(path: str, params: dict[str, Any] | None = None, client: httpx.Client | None = None):
    """The response's "data", or None on 404. Other errors raise."""
    params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    owned = client is None
    client = client or _client()
    try:
        response = client.get(path, params=params)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()["data"]
    finally:
        if owned:
            client.close()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")


def _tool(name: str, client: httpx.Client | None = None) -> dict | None:
    """A tool by slug, or by name when exactly one published tool matches it."""
    found = _get(f"/tools/{_slug(name)}/", None, client)
    if found is not None:
        return found
    matches = _get("/tools/", {"q": name.strip()}, client) or []
    exact = [m for m in matches if m["name"].lower() == name.strip().lower()]
    pick = exact or (matches if len(matches) == 1 else [])
    return _get(f"/tools/{pick[0]['slug']}/", None, client) if pick else None


def _plan(plan: dict) -> dict:
    """A plan in the API's own words, without the volume steps."""
    return {key: plan.get(key) for key in (
        "name", "price_monthly", "price_annual_monthly", "currency", "price_is_from", "price_note",
        "billing_basis", "limits", "extra_fees", "source_url", "checked_on",
    )}


def _covering_step(plan: dict, volume: int, basis: str | None):
    """The smallest published step of this plan that covers `volume` in `basis`, else None."""
    if plan.get("sold_from_volume") and volume < plan["sold_from_volume"]:
        return None
    for tier in plan.get("tiers", []):
        if basis and tier["unit"] != basis:
            continue
        if tier["volume_up_to"] >= volume:
            return tier
    return None


def compare(tools: list[str], volume: int | None = None, basis: str | None = None,
            client: httpx.Client | None = None) -> dict:
    basis = basis.strip().lower() if basis else None
    results = []
    for name in tools[:10]:
        tool = _tool(name, client)
        if tool is None:
            results.append({"tool": name, "found": False,
                            "note": "No published tool with this name or slug. See find_tools."})
            continue
        row = {
            "tool": tool["name"], "slug": tool["slug"], "found": True,
            "review_url": tool["review_url"], "pricing_url": tool["pricing_url"],
            "checked_on": tool["checked_on"],
            "plans": [_plan(p) for p in tool["plans"]],
        }
        if volume is not None:
            units = sorted({t["unit"] for p in tool["plans"] for t in p.get("tiers", [])})
            if not units:
                row["at_volume"] = {"note": "This tool publishes no volume steps; compare its plans' limits instead."}
            elif basis and basis not in units:
                row["at_volume"] = {"note": f"Skipped: this tool's prices step by {', '.join(units)}, not {basis}."}
            elif not basis and len(units) > 1:
                row["at_volume"] = {"note": f"Prices step by {', '.join(units)}: pass basis to pick one."}
            else:
                unit = basis or units[0]
                hits = []
                for plan in tool["plans"]:
                    step = _covering_step(plan, volume, unit)
                    if step:
                        hits.append({"plan": plan["name"], "volume_up_to": step["volume_up_to"], "unit": step["unit"],
                                     "price_monthly": step["price_monthly"],
                                     "price_annual_monthly": step["price_annual_monthly"],
                                     "currency": plan["currency"], "source_url": plan["source_url"],
                                     "checked_on": plan["checked_on"]})
                hits.sort(key=lambda h: h["price_monthly"])
                row["at_volume"] = {
                    "volume": volume, "unit": unit,
                    "cheapest": hits[0] if hits else None,
                    "covering_plans": hits,
                    "note": None if hits else f"No published step covers {volume:,} {unit}: the vendor may quote it.",
                }
        results.append(row)
    return {"volume": volume, "basis": basis, "results": results, "credit": CREDIT}


def _categories_for(text: str, categories: list[dict]) -> list[str]:
    slugs = {c["slug"] for c in categories}
    query = text.strip().lower()
    if _slug(query) in slugs:
        return [_slug(query)]
    scores = {}
    for word in re.findall(r"[a-z0-9-]+", query):
        for c in categories:
            words = set(re.findall(r"[a-z0-9]+", f"{c['slug']} {c['name'].lower()}"))
            if CATEGORY_WORDS.get(word) == c["slug"]:
                scores[c["slug"]] = scores.get(c["slug"], 0) + 2
            elif word in words:
                scores[c["slug"]] = scores.get(c["slug"], 0) + 1
    best = max(scores.values(), default=0)
    return sorted(slug for slug, score in scores.items() if score == best) if best else []


def find(task_or_category: str, max_monthly_price: float | None = None, free_plan: bool | None = None,
         limit: int = 10, client: httpx.Client | None = None) -> dict:
    categories = _get("/categories/", None, client) or []
    picked = _categories_for(task_or_category, categories)
    rows = []
    for slug in picked:
        rows += _get("/tools/", {"category": slug}, client) or []
    if not picked:
        rows = _get("/tools/", {"q": task_or_category.strip()}, client) or []
    if max_monthly_price is not None:
        rows = [r for r in rows if r["starting_price_monthly"] is not None
                and r["starting_price_monthly"] <= max_monthly_price]
    if free_plan is not None:
        rows = [r for r in rows if r["free_plan"] is free_plan]
    rows.sort(key=lambda r: (r["starting_price_monthly"] is None, r["starting_price_monthly"] or 0, r["name"]))
    limit = max(1, min(int(limit), 50))
    return {
        "query": task_or_category,
        "categories": picked,
        "order": "lowest published paid monthly price first; tools with no published price last",
        "results": rows[:limit],
        "note": None if picked or rows else "No category or tool matched. Categories: " + ", ".join(
            c["slug"] for c in categories),
        "credit": CREDIT,
    }


def tool_pricing(tool: str, client: httpx.Client | None = None) -> dict:
    found = _tool(tool, client)
    if found is None:
        return {"tool": tool, "found": False,
                "note": "No published tool with this name or slug. See find_tools.", "credit": CREDIT}
    return {**found, "found": True, "credit": CREDIT}


def marketplace_fees(platform: str, item_price: float, shipping_charged: float = 0,
                     options: dict[str, str] | None = None, client: httpx.Client | None = None) -> dict:
    key = PLATFORM_WORDS.get(platform.strip().lower(), _slug(platform).replace("-", "_"))
    params = {"platform": key, "item_price": f"{item_price:.2f}", "shipping_charged": f"{shipping_charged:.2f}"}
    params.update(options or {})
    data = _get("/fees/marketplaces/", params, client)
    if data is None:
        listing = _get("/fees/marketplaces/", None, client) or {"platforms": []}
        return {"platform": platform, "found": False,
                "platforms": [p["platform"] for p in listing["platforms"]], "credit": CREDIT}
    row = data["platforms"][0]
    return {
        "platform": row["name"],
        "found": True,
        "scope": row["scope"],
        "estimate": row["estimate"],
        "notes": row["notes"],
        "options": [{"id": o["id"], "default": o["default"], "choices": [c["value"] for c in o["choices"]]}
                    for o in row["options"]],
        "sources": row["sources"],
        "checked_on": row["checked_on"],
        "guide_url": row["guide_url"],
        "currency": data["currency"],
        "credit": CREDIT,
    }


@server.tool()
def compare_pricing(tools: list[str], volume: int | None = None, basis: str | None = None) -> dict:
    """Compare the published plans of several e-commerce tools side by side, each with its check date.

    tools: names or slugs, e.g. ["klaviyo", "mailchimp", "omnisend"] (up to 10).
    volume: optional monthly volume, e.g. 5000. With it, each tool gets the cheapest published volume
    step that covers it. basis: the unit of that volume, e.g. "contacts", "orders", "labels",
    "shipments", "profiles". Tools whose prices step by a different unit are skipped with a note.
    """
    return compare(tools, volume, basis)


@server.tool()
def find_tools(task_or_category: str, max_monthly_price: float | None = None, free_plan: bool | None = None,
               limit: int = 10) -> dict:
    """Find e-commerce tools for a task or category, cheapest published starting price first.

    task_or_category: words like "email marketing", "shipping labels", "reviews", "subscriptions" or a
    category slug. max_monthly_price: keep tools whose cheapest paid plan is at or below this.
    free_plan: true for tools with a free plan only. Each result links to the review and pricing page.
    """
    return find(task_or_category, max_monthly_price, free_plan, limit)


@server.tool()
def get_tool_pricing(tool: str) -> dict:
    """One tool's plans: prices, annual billing, limits, extra fees, volume steps, the vendor page each
    price was read from and the date, plus the tools on Commercelogica's alternatives page.

    tool: a name or slug, e.g. "ShipStation" or "shipstation".
    """
    return tool_pricing(tool)


@server.tool()
def estimate_marketplace_fees(platform: str, item_price: float, shipping_charged: float = 0,
                              options: dict[str, str] | None = None) -> dict:
    """Marketplace seller fees on one US sale, from the published rates (Commercelogica's calculation).

    platform: "ebay", "etsy", "amazon", "walmart", "tiktok", "poshmark", "mercari" or "depop".
    item_price and shipping_charged in USD. options: platform settings such as {"category": "footwear"}
    for Amazon; the answer lists each platform's option ids and choices. Returns each fee line, the
    total seller fees, the proceeds, the sources and the date they were read.
    """
    return marketplace_fees(platform, item_price, shipping_charged, options)


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
