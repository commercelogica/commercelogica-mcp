# Commercelogica MCP server

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-commercelogica-commercelogica-mcp-0c9f4fbb/badge.svg)](https://www.tensorblock.co/mcp/servers/github-commercelogica-commercelogica-mcp-0c9f4fbb)

<!-- mcp-name: io.github.commercelogica/commercelogica-mcp -->

E-commerce software prices and US marketplace seller fees for AI assistants. Every price comes with the
date it was read.

[Commercelogica](https://commercelogica.com) reads the plan prices of e-commerce software (shipping,
inventory, email and SMS marketing, reviews, helpdesk, subscriptions, returns and more) on each vendor's
own pricing page and publishes each figure with the date. It also publishes the fee rules of eight US
marketplaces. This server lets an assistant query that data through the public read-only API at
`https://commercelogica.com/api/v1/`.

## Tools

| Tool | What it returns |
|---|---|
| `compare_pricing(tools, volume=None, basis=None)` | The published plans of up to 10 tools side by side. With a monthly `volume` (and its unit, `basis`, such as `contacts`, `orders` or `labels`), the cheapest published volume step that covers it for each tool. Tools whose prices step by another unit are skipped with a note. |
| `find_tools(task_or_category, max_monthly_price=None, free_plan=None, limit=10)` | Tools for a task or category, lowest published starting price first, with links to the review and pricing pages. |
| `get_tool_pricing(tool)` | One tool's plans: monthly and annual-billing prices, limits, extra fees, volume steps, the vendor page each price was read from, the date, and the tools on Commercelogica's alternatives page. |
| `estimate_marketplace_fees(platform, item_price, shipping_charged=0, options=None)` | Seller fees on one sale on eBay, Etsy, Amazon, Walmart, TikTok Shop, Poshmark, Mercari or Depop: each fee line, the total and the proceeds, with the official sources and the date they were read. |

The server adds no figure of its own. It filters and orders what the API returns. The API computes fee
estimates from the published rates, and they are labelled as Commercelogica's calculation.

## How to read the numbers

- `checked_on` is the day Commercelogica read the vendor's page. Quote it with the figure.
- A `null` price means the vendor publishes no number (quote only or custom pricing). It does not mean
  free. A free plan has the price `0`.
- Prices are in the vendor's currency (`currency`); nothing is converted.
- `score` is Commercelogica's editorial score out of 10, present only where a review is published.
- This is a price list. It is not financial advice and not a recommendation of any vendor.

## Install

```bash
pip install commercelogica-mcp
```

This installs the `commercelogica-mcp` command, which runs the server over stdio. With
[uv](https://docs.astral.sh/uv/) you can skip the install and run `uvx commercelogica-mcp`.

### Claude Desktop

Add this to `claude_desktop_config.json` (Settings, Developer, Edit Config), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "commercelogica": {
      "command": "uvx",
      "args": ["commercelogica-mcp"]
    }
  }
}
```

If you installed with pip, use `"command": "commercelogica-mcp"` and no `args`. If the app cannot find
the command, give its full path (`which uvx` or `which commercelogica-mcp` prints it).

### Cursor

Add the same block to `~/.cursor/mcp.json` for every project, or to `.cursor/mcp.json` in one project.

### Claude Code

```bash
claude mcp add commercelogica -- uvx commercelogica-mcp
```

### Docker

```bash
docker build -t commercelogica-mcp .
docker run -i --rm commercelogica-mcp
```

The image is built from this repository and runs the server over stdio. It needs no API key, environment
variables or secrets.

### From source

```bash
uvx --from git+https://github.com/commercelogica/commercelogica-mcp commercelogica-mcp
```

The server talks to `https://commercelogica.com/api/v1`. Set `COMMERCELOGICA_API_URL` to point it
elsewhere. The API allows 60 requests a minute per IP and is documented at
https://commercelogica.com/data/.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest
```

The tests use a mock transport and make no network calls.

## Releasing

Bump the version in four places: `version` in `pyproject.toml`, both `version` fields in `server.json`,
and `version=` in `src/commercelogica_mcp/server.py`. Commit, then push a tag that matches, for example
`v0.1.1`. The `publish` workflow tests, builds and publishes to PyPI through Trusted Publishing. No token
is stored in this repository.

## Licence

The code is MIT. The data is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): credit
Commercelogica with a link to https://commercelogica.com, and keep each price's date beside it. The API
and the CSV download are documented at https://commercelogica.com/data/.
