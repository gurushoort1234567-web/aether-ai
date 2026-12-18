"""Finance and trading information tools. No brokerage execution is implemented."""
import json
from api_clients import ProviderError, coingecko_price, indian_stock, tavily_search


def _j(value):
    return json.dumps(value, ensure_ascii=False)


def _safe_call(fn, *args, **kwargs):
    try:
        return _j(fn(*args, **kwargs))
    except ProviderError as exc:
        return _j({"status": "provider_error", "reason": str(exc)})


def register_finance_tools(mcp, ai_generate):
    @mcp.tool()
    def get_market_status(market: str = "NSE") -> str:
        """Get market status; unavailable until a dedicated exchange-session source is configured."""
        return _j({"status": "unavailable", "market": market,
                   "reason": "The configured IndianAPI stock endpoint does not document an exchange-session status endpoint."})

    @mcp.tool()
    def get_stock_price(symbol: str, exchange: str = "NSE") -> str:
        """Get an Indian stock quote from IndianAPI, with provider and retrieval timestamp."""
        if not symbol.strip():
            return _j({"error": "symbol is required"})
        if exchange.strip().upper() not in {"NSE", "BSE"}:
            return _j({"error": "exchange must be NSE or BSE"})
        return _safe_call(indian_stock, symbol, exchange)

    @mcp.tool()
    def get_crypto_price(symbol: str, currency: str = "USD") -> str:
        """Get a CoinGecko crypto quote and 24-hour change."""
        if not symbol.strip() or not currency.strip():
            return _j({"error": "symbol and currency are required"})
        return _safe_call(coingecko_price, symbol, currency)

    @mcp.tool()
    def get_nifty_data(index: str = "NIFTY 50") -> str:
        """Nifty index data is unavailable until a documented index endpoint is configured."""
        return _j({"status": "unavailable", "index": index,
                   "reason": "The currently documented IndianAPI stock endpoint covers company quotes; a verified index endpoint has not been configured."})

    @mcp.tool()
    def get_market_news(topic: str = "Indian stock market", limit: int = 10) -> str:
        """Search current finance news using Tavily and return source links and dates when available."""
        if not topic.strip():
            return _j({"error": "topic is required"})
        return _safe_call(tavily_search, topic, max(1, min(int(limit), 10)), "news", "week")

    @mcp.tool()
    def get_stock_analysis(symbol: str, horizon: str = "long-term",
                           risk_profile: str = "moderate") -> str:
        """Generate educational stock-analysis guidance; not personalized financial advice."""
        if not symbol.strip():
            return _j({"error": "symbol is required"})
        return ai_generate(
            "Provide educational analysis framework for stock " + symbol +
            f". Horizon: {horizon}; risk profile: {risk_profile}. "
            "Do not invent current price/fundamentals. Clearly separate known general context "
            "from data that must be verified, list risks, and state that this is not financial advice.",
            "auto")

    @mcp.tool()
    def get_crypto_analysis(symbol: str, horizon: str = "long-term") -> str:
        """Generate educational crypto-analysis guidance without inventing live market data."""
        if not symbol.strip():
            return _j({"error": "symbol is required"})
        return ai_generate(
            f"Give an educational analysis framework for {symbol}, horizon {horizon}. "
            "Do not invent live prices or on-chain data. Explain volatility, risks, and verification steps. "
            "This is not financial advice.", "auto")

    @mcp.tool()
    def get_portfolio_summary(holdings_json: str = "[]") -> str:
        """Summarize user-supplied holdings; no brokerage account is accessed."""
        try:
            holdings = json.loads(holdings_json)
            if not isinstance(holdings, list):
                raise ValueError()
            total_cost = sum(float(x.get("quantity", 0)) * float(x.get("average_price", 0)) for x in holdings)
            total_value = sum(float(x.get("quantity", 0)) * float(x.get("current_price", 0)) for x in holdings)
            pnl = total_value - total_cost
            return _j({"source": "user_supplied", "holdings_count": len(holdings),
                       "cost_value": round(total_cost, 2), "current_value": round(total_value, 2),
                       "profit_loss": round(pnl, 2),
                       "return_percent": round((pnl / total_cost) * 100, 2) if total_cost else None})
        except (ValueError, TypeError, AttributeError, json.JSONDecodeError):
            return _j({"error": "holdings_json must be a JSON array of objects with quantity, average_price and current_price."})

    @mcp.tool()
    def get_watchlist() -> str:
        """Read a watchlist when persistent watchlist storage is configured."""
        return _j({"status": "unavailable", "items": [],
                   "reason": "Persistent watchlist storage is not configured."})

    @mcp.tool()
    def manage_watchlist(action: str, symbol: str) -> str:
        """Request a watchlist change; no persistent storage is configured yet."""
        if action.strip().lower() not in {"add", "remove"}:
            return _j({"error": "action must be add or remove"})
        if not symbol.strip():
            return _j({"error": "symbol is required"})
        return _j({"status": "unavailable", "requested_action": action.lower(), "symbol": symbol,
                   "reason": "Persistent watchlist storage is not configured; no change was made."})

    @mcp.tool()
    def calculate_profit_loss(quantity: float, buy_price: float,
                              sell_price: float, fees: float = 0.0) -> str:
        """Calculate gross and net profit/loss from user-supplied values."""
        if quantity < 0 or buy_price < 0 or sell_price < 0 or fees < 0:
            return _j({"error": "quantity, prices and fees must be non-negative"})
        invested = quantity * buy_price
        proceeds = quantity * sell_price
        pnl = proceeds - invested - fees
        return _j({"invested": round(invested, 2), "proceeds": round(proceeds, 2),
                   "fees": round(fees, 2), "net_profit_loss": round(pnl, 2),
                   "return_percent": round(pnl / invested * 100, 2) if invested else None})

    @mcp.tool()
    def calculate_risk_reward(entry_price: float, stop_loss: float,
                              target_price: float, quantity: float = 1.0) -> str:
        """Calculate risk, potential reward and reward-to-risk ratio for supplied prices."""
        if entry_price <= 0 or quantity <= 0 or stop_loss < 0 or target_price < 0:
            return _j({"error": "entry_price and quantity must be positive; other prices non-negative"})
        risk_per_unit = abs(entry_price - stop_loss)
        reward_per_unit = abs(target_price - entry_price)
        if risk_per_unit == 0:
            return _j({"error": "stop_loss must differ from entry_price"})
        return _j({"risk_amount": round(risk_per_unit * quantity, 2),
                   "potential_reward": round(reward_per_unit * quantity, 2),
                   "reward_to_risk": round(reward_per_unit / risk_per_unit, 3)})

    @mcp.tool()
    def get_trading_alerts() -> str:
        """Read configured trading alerts; this tool never places trades."""
        return _j({"status": "unavailable", "alerts": [],
                   "reason": "No alert store or market-data trigger is configured."})

    @mcp.tool()
    def explain_market_terms(term: str, language: str = "Punjabi") -> str:
        """Explain a stock-market or trading term in the requested language."""
        if not term.strip():
            return _j({"error": "term is required"})
        return ai_generate(f"Explain the market term '{term}' in simple {language}, with one practical example.", "auto")
