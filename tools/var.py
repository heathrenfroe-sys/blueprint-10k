import math
import numpy as np
from scipy.stats import norm
from mcp.server.fastmcp import FastMCP


def parametric_var(
    returns: list[float],
    confidence: float = 0.99,
    horizon: int = 1,
    position_value: float = 1.0,
) -> dict:
    arr = np.array(returns, dtype=float)
    mu = float(np.mean(arr))
    sigma = float(np.std(arr, ddof=1))
    z = norm.ppf(1 - confidence)
    # VaR = -(mu + z * sigma) * sqrt(horizon), scaled to position value
    var_pct = -(mu + z * sigma) * math.sqrt(horizon)
    var_dollar = var_pct * position_value
    cvar_pct = -(mu - sigma * norm.pdf(z) / (1 - confidence)) * math.sqrt(horizon)
    cvar_dollar = cvar_pct * position_value
    return {
        "var_pct": round(var_pct, 6),
        "var_dollar": round(var_dollar, 2),
        "cvar_pct": round(cvar_pct, 6),       # Expected Shortfall
        "cvar_dollar": round(cvar_dollar, 2),
        "confidence": confidence,
        "horizon_days": horizon,
        "z_score": round(z, 4),
        "mu": round(mu, 6),
        "sigma": round(sigma, 6),
        "n_observations": len(arr),
    }


def register_var_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_parametric_var(
        returns: list,
        confidence: float = 0.99,
        horizon: int = 1,
        position_value: float = 1.0,
    ) -> dict:
        """
        Parametric (variance-covariance) Value at Risk + Expected Shortfall.
        returns: list of daily return decimals (e.g. [0.01, -0.02, ...]).
        confidence: VaR confidence level (default 0.99 = 99%).
        horizon: holding period in days (default 1). Scales sigma by sqrt(horizon).
        position_value: notional position size in dollars (default 1.0 = percentage output).
        Returns var_pct, var_dollar, cvar_pct (Expected Shortfall), cvar_dollar.
        """
        return parametric_var(returns, confidence, horizon, position_value)
