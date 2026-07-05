import yfinance as yf
from mcp.server.fastmcp import FastMCP


def fetch_options_chain(ticker: str, num_expiries: int = 4) -> dict:
    t = yf.Ticker(ticker.upper())
    expiries = t.options[:num_expiries]
    if not expiries:
        return {"ticker": ticker.upper(), "spot": None, "chains": {}, "error": "No options data available"}

    info = t.info
    hist = t.history(period="30d")
    spot = info.get("currentPrice") or (float(hist["Close"].iloc[-1]) if not hist.empty else None)

    # Historical volatility (30-day annualized)
    if not hist.empty and len(hist) >= 2:
        import numpy as np
        log_returns = np.log(hist["Close"] / hist["Close"].shift(1)).dropna()
        hv_30d = float(log_returns.std() * np.sqrt(252))
    else:
        hv_30d = None

    chains = {}
    for exp in expiries:
        chain = t.option_chain(exp)
        chains[exp] = {
            "calls": chain.calls[
                ["strike", "lastPrice", "bid", "ask", "impliedVolatility", "openInterest", "volume"]
            ].to_dict(orient="records"),
            "puts": chain.puts[
                ["strike", "lastPrice", "bid", "ask", "impliedVolatility", "openInterest", "volume"]
            ].to_dict(orient="records"),
        }

    return {
        "ticker": ticker.upper(),
        "spot": spot,
        "hv_30d": round(hv_30d, 4) if hv_30d else None,
        "expiries": expiries,
        "chains": chains,
    }


def register_market_data_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_yfinance_fetch(ticker: str) -> dict:
        """Fetch live price, market cap, and key stats for a ticker from Yahoo Finance."""
        t = yf.Ticker(ticker.upper())
        info = t.info

        # Pull recent close as fallback when currentPrice is absent (e.g. off-hours)
        hist = t.history(period="1d")
        recent_close = float(hist["Close"].iloc[-1]) if not hist.empty else None

        return {
            "ticker": ticker.upper(),
            "price": info.get("currentPrice") or recent_close,
            "previous_close": info.get("previousClose"),
            "market_cap": info.get("marketCap"),
            "pe_ratio_trailing": info.get("trailingPE"),
            "pe_ratio_forward": info.get("forwardPE"),
            "eps_trailing": info.get("trailingEps"),
            "revenue_ttm": info.get("totalRevenue"),
            "ebitda": info.get("ebitda"),
            "total_debt": info.get("totalDebt"),
            "total_cash": info.get("totalCash"),
            "shares_outstanding": info.get("sharesOutstanding"),
            "52w_high": info.get("fiftyTwoWeekHigh"),
            "52w_low": info.get("fiftyTwoWeekLow"),
            "beta": info.get("beta"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "short_name": info.get("shortName"),
        }

    @mcp.tool()
    def mcp_yfinance_options_fetch(ticker: str, num_expiries: int = 4) -> dict:
        """
        Fetch live options chain + spot price + 30-day historical volatility.
        Returns nearest num_expiries expiration dates with full call/put chains.
        Used by the Options Strategist to assess IV regime and price strategies.
        """
        return fetch_options_chain(ticker, num_expiries)
