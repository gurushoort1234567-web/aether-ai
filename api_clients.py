"""Small, bounded HTTP clients for configured AETHER AI data providers."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone


class ProviderError(RuntimeError):
    pass


def _request_json(url, headers=None, method="GET", payload=None, timeout=12):
    body = None
    request_headers = {"Accept": "application/json", "User-Agent": "AETHER-AI/1.0"}
    if headers:
        request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(2_000_000)
            return json.loads(raw.decode("utf-8")), response.status
    except urllib.error.HTTPError as exc:
        # Never include request headers or credentials in error messages.
        detail = exc.read(1000).decode("utf-8", "replace")
        raise ProviderError("HTTP " + str(exc.code) + ": " + detail[:500]) from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProviderError(type(exc).__name__ + ": " + str(exc)[:300]) from None


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def coingecko_price(symbol, currency="USD"):
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if not key:
        return {"status": "unavailable", "reason": "COINGECKO_API_KEY is not configured."}
    ids = {
        "BTC": "bitcoin", "BITCOIN": "bitcoin",
        "ETH": "ethereum", "ETHEREUM": "ethereum",
        "DOGE": "dogecoin", "DOGECOIN": "dogecoin",
        "SOL": "solana", "SOLANA": "solana",
        "XRP": "ripple", "ADA": "cardano",
        "BNB": "binancecoin", "TRX": "tron",
        "USDT": "tether", "USDC": "usd-coin",
    }
    coin_id = ids.get(symbol.strip().upper(), symbol.strip().lower())
    quote = currency.strip().lower()
    params = urllib.parse.urlencode({
        "ids": coin_id, "vs_currencies": quote,
        "include_24hr_change": "true", "include_last_updated_at": "true",
    })
    data, _ = _request_json(
        "https://api.coingecko.com/api/v3/simple/price?" + params,
        headers={"x-cg-demo-api-key": key},
    )
    item = data.get(coin_id) if isinstance(data, dict) else None
    if not isinstance(item, dict) or quote not in item:
        return {"status": "not_found", "symbol": symbol, "currency": currency,
                "source": "CoinGecko", "retrieved_at": _stamp()}
    return {"status": "ok", "symbol": symbol.upper(), "coin_id": coin_id,
            "currency": currency.upper(), "price": item.get(quote),
            "change_24h_percent": item.get(quote + "_24h_change"),
            "provider_updated_at": item.get("last_updated_at"),
            "retrieved_at": _stamp(), "source": "CoinGecko Demo API"}


def indian_stock(symbol, exchange="NSE"):
    key = os.environ.get("INDIANAPI_KEY", "").strip()
    if not key:
        return {"status": "unavailable", "reason": "INDIANAPI_KEY is not configured."}
    # IndianAPI documents stock.indianapi.in for Free/Hobby plans.
    # Header name can be overridden if the provider changes its authentication scheme.
    base = os.environ.get("INDIANAPI_BASE_URL", "https://stock.indianapi.in").rstrip("/")
    header_name = os.environ.get("INDIANAPI_KEY_HEADER", "x-api-key").strip()
    params = urllib.parse.urlencode({"name": symbol.strip()})
    data, _ = _request_json(base + "/stock?" + params, headers={header_name: key})
    if not isinstance(data, dict):
        raise ProviderError("Unexpected stock API response format.")
    prices = data.get("currentPrice") or {}
    exch = exchange.strip().upper()
    price = prices.get(exch)
    if price is None:
        return {"status": "not_found", "symbol": symbol, "exchange": exch,
                "source": "IndianAPI", "retrieved_at": _stamp(),
                "reason": "No price for the requested exchange was returned."}
    return {"status": "ok", "symbol": data.get("tickerId", symbol),
            "company": data.get("companyName"), "exchange": exch, "price": price,
            "percent_change": data.get("percentChange"), "year_high": data.get("yearHigh"),
            "year_low": data.get("yearLow"), "retrieved_at": _stamp(),
            "source": "IndianAPI"}


def tavily_search(query, limit=5, topic="general", time_range=None):
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not key:
        return {"status": "unavailable", "reason": "TAVILY_API_KEY is not configured."}
    payload = {
        "query": query,
        "max_results": max(1, min(int(limit), 10)),
        "search_depth": "basic",
        "topic": topic if topic in {"general", "news"} else "general",
        "include_answer": "basic",
        "include_raw_content": False,
    }
    if time_range in {"day", "week", "month", "year"}:
        payload["time_range"] = time_range
    data, _ = _request_json(
        "https://api.tavily.com/search",
        headers={"Authorization": "Bearer " + key},
        method="POST", payload=payload,
    )
    if not isinstance(data, dict):
        raise ProviderError("Unexpected Tavily response format.")
    results = []
    for item in data.get("results", [])[:10]:
        if isinstance(item, dict):
            results.append({
                "title": item.get("title"), "url": item.get("url"),
                "content": item.get("content"), "score": item.get("score"),
                "published_date": item.get("published_date"),
            })
    return {"status": "ok", "query": query, "answer": data.get("answer"),
            "results": results, "retrieved_at": _stamp(), "source": "Tavily"}
