from math import log, sqrt, exp
from scipy.stats import norm
from mcp.server.fastmcp import FastMCP


def _d1_d2(S: float, K: float, T: float, r: float, sigma: float) -> tuple[float, float]:
    d1 = (log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)
    return d1, d2


def black_scholes(S: float, K: float, T: float, r: float,
                  sigma: float, option: str = "call") -> dict:
    d1, d2 = _d1_d2(S, K, T, r, sigma)
    if option == "call":
        price = S * norm.cdf(d1) - K * exp(-r * T) * norm.cdf(d2)
    else:
        price = K * exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)
    return {
        "price": round(price, 4),
        "d1": round(d1, 6),
        "d2": round(d2, 6),
        "option_type": option,
        "inputs": {"S": S, "K": K, "T": T, "r": r, "sigma": sigma},
    }


def compute_greeks(S: float, K: float, T: float, r: float,
                   sigma: float, option: str = "call") -> dict:
    d1, d2 = _d1_d2(S, K, T, r, sigma)
    sign = 1 if option == "call" else -1
    delta = sign * norm.cdf(sign * d1)
    gamma = norm.pdf(d1) / (S * sigma * sqrt(T))
    vega = S * norm.pdf(d1) * sqrt(T) / 100           # per 1% move in vol
    theta = (-(S * norm.pdf(d1) * sigma) / (2 * sqrt(T))
             - sign * r * K * exp(-r * T) * norm.cdf(sign * d2)) / 365
    rho = sign * K * T * exp(-r * T) * norm.cdf(sign * d2) / 100
    return {
        "delta": round(delta, 6),
        "gamma": round(gamma, 6),
        "vega": round(vega, 6),    # $ per 1% IV change
        "theta": round(theta, 6),  # $ per calendar day
        "rho": round(rho, 6),      # $ per 1% rate change
        "option_type": option,
    }


def strategy_metrics(legs: list[dict]) -> dict:
    """
    Compute max gain, max loss, and breakevens for a multi-leg options strategy.
    Each leg: {type: 'call'|'put'|'stock', action: 'buy'|'sell',
               strike: float, premium: float, quantity: int}
    quantity is number of contracts (each = 100 shares).
    """
    # Build P&L at a range of expiry prices
    import numpy as np
    spot_range = np.linspace(0, max(l.get("strike", 100) for l in legs) * 2.5, 5000)
    pnl = np.zeros(len(spot_range))

    net_premium = 0.0
    for leg in legs:
        strike = leg.get("strike", 0)
        premium = leg.get("premium", 0)
        qty = leg.get("quantity", 1) * 100  # contracts → shares
        action = leg.get("action", "buy")
        ltype = leg.get("type", "call")
        multiplier = 1 if action == "buy" else -1

        if ltype == "call":
            payoff = np.maximum(spot_range - strike, 0)
        elif ltype == "put":
            payoff = np.maximum(strike - spot_range, 0)
        else:  # stock
            payoff = spot_range - strike

        pnl += multiplier * (payoff - premium) * qty
        net_premium += multiplier * premium * qty

    max_gain = float(np.max(pnl))
    max_loss = float(np.min(pnl))

    # Breakevens: where P&L crosses zero
    sign_changes = np.where(np.diff(np.sign(pnl)))[0]
    breakevens = [round(float(spot_range[i]), 2) for i in sign_changes]

    return {
        "net_premium": round(net_premium, 2),
        "max_gain": round(max_gain, 2) if max_gain < 1e9 else "unlimited",
        "max_loss": round(max_loss, 2),
        "breakevens": breakevens,
    }


def register_options_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_black_scholes_calculator(
        S: float, K: float, T: float, r: float, sigma: float,
        option: str = "call",
    ) -> dict:
        """
        Black-Scholes option price. Pure deterministic math.
        S: spot price, K: strike, T: time to expiry in years,
        r: risk-free rate (decimal), sigma: implied vol (decimal),
        option: 'call' or 'put'.
        """
        return black_scholes(S, K, T, r, sigma, option)

    @mcp.tool()
    def mcp_compute_greeks(
        S: float, K: float, T: float, r: float, sigma: float,
        option: str = "call",
    ) -> dict:
        """
        Compute all five Greeks: Delta, Gamma, Vega, Theta, Rho.
        Same inputs as mcp_black_scholes_calculator.
        Vega = $ change per 1% IV move. Theta = $ per calendar day. Rho = $ per 1% rate move.
        """
        return compute_greeks(S, K, T, r, sigma, option)

    @mcp.tool()
    def mcp_strategy_metrics(legs: list) -> dict:
        """
        Compute max gain, max loss, net premium, and breakevens for a multi-leg options strategy.
        legs: list of {type: 'call'|'put'|'stock', action: 'buy'|'sell',
                       strike: float, premium: float, quantity: int}
        """
        return strategy_metrics(legs)
